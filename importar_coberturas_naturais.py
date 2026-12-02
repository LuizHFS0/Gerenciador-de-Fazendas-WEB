#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Importa SOMENTE as coberturas naturais transcritas do caderno "Cobertura"
da Fazenda Sonho Meu para o módulo atual de bezerros do FazendaWEB.

Uso:
  python3 importar_coberturas_naturais.py /srv/fazendaweb/dados/fazendas/1.db
  python3 importar_coberturas_naturais.py /srv/fazendaweb/dados/fazendas/1.db --aplicar

Sem --aplicar, executa apenas a conferência (dry-run).
Não cria backup. Cadastra automaticamente as vacas ausentes no Lote 1 com dados mínimos. Não cadastra touros nem registra IA, partos ou leite.
"""

import argparse
import sqlite3
import sys
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

# Dados transcritos do caderno natural (52 eventos, ano 2026).
# Touro None significa que o caderno não identificou o touro.
# "Touro" é mantido literalmente quando essa foi a anotação.
COBERTURAS = [
    ("Safira",     "2026-02-07", "Diamante"),
    ("Rainha",     "2026-02-13", "Diamante"),
    ("Fortaleza",  "2026-03-31", "Diamante"),
    ("Boneca",     "2026-04-02", "Diorge"),
    ("Mariana",    "2026-04-02", "Diorge"),
    ("Pituxa",     "2026-04-19", "Diorge"),
    ("Safira",     "2026-04-05", "Girolando"),
    ("Janaúba",    "2026-04-10", "Nelore (B2)"),
    ("Pakita",     "2026-04-12", "Diorge"),
    ("Fumaça",     "2026-04-13", "Diorge"),
    ("Lagoa",      "2026-04-19", "Diorge"),
    ("Fortaleza",  "2026-04-19", "Diorge"),
    ("Mariana",    "2026-04-21", "Girolando"),
    ("Belinha",    "2026-04-28", "Diorge"),
    ("Confiança",  "2026-04-28", "Diorge"),
    ("Princesa",   "2026-04-30", "Diorge"),
    ("Cristina",   "2026-04-30", "Girolando"),
    ("Vitória",    "2026-05-01", "Girolando"),
    ("Esperança",  "2026-05-04", "Diorge"),
    ("Gaúcha",     "2026-06-02", "Diorge"),
    ("Sofia",      "2026-07-03", "Diorge"),
    ("Garrincha",  "2026-07-05", "Girolando"),
    ("Fortaleza",  "2026-07-10", "Girolando"),
    ("Gaúcha",     "2026-07-10", "Nelore"),
    ("Samanta",    "2026-07-13", "Nelore"),
    ("Pakita",     "2026-06-24", None),
    ("Lagoa",      "2026-07-28", "Nelore"),
    ("Fortaleza",  "2026-07-31", "Girolando"),
    ("Luciana",    "2026-08-01", "Nelore"),
    ("Pipoca",     "2026-08-05", "Girolando"),
    ("Larissa",    "2026-08-12", "Nelore"),
    ("Jaíba",      "2026-08-22", "Nelore"),
    ("Girafa",     "2026-09-03", "Nelore"),
    ("Mariana",    "2026-09-05", "Nelore"),
    ("Juliana",    "2026-09-09", "Nelore"),
    ("Pandora",    "2026-09-09", "Nelore"),
    ("Amazona",    "2026-09-09", None),
    ("Fortuna",    "2026-09-18", None),
    ("Nigrinha",   "2026-09-18", "Nelore"),
    ("Amazona",    "2026-09-19", None),
    ("Girafa",     "2026-09-26", None),
    ("Jaíba",      "2026-09-28", None),
    ("Lagoa",      "2026-09-28", "Nelore"),
    ("Cutia",      "2026-06-30", "Touro"),
    ("Baiana",     "2026-08-30", None),
    ("Janaúba",    "2026-10-02", None),
    ("Nigrinha",   "2026-10-03", None),
    ("Mulata",     "2026-10-16", None),
    ("Estrela",    "2026-10-19", None),
    ("Catita",     "2026-11-06", None),
    ("Caretinha",  "2026-11-09", None),
    ("Serenata",   "2026-11-17", "Touro"),
]

# Somente equivalências ortográficas seguras. Não unir Sofia e Safira,
# nem Pantera e Meia-noite.
ALIASES = {
    "jaiba": "jaíba",
    "janauba": "janaúba",
    "vitoria": "vitória",
    "confianca": "confiança",
    "esperanca": "esperança",
    "gaucha": "gaúcha",
}


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.casefold().split())


def tabela_existe(conn, nome):
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nome,)
    ).fetchone() is not None


def exigir_esquema(conn):
    obrigatorias = {
        "animais": {"id", "nome", "sexo", "ativo"},
        "ciclos_reprodutivos": {
            "id", "vaca_id", "tipo_cobertura", "touro_id", "touro_texto",
            "data_cobertura", "data_prevista_parto", "status",
            "data_encerramento", "observacoes",
        },
    }
    for tabela, colunas in obrigatorias.items():
        if not tabela_existe(conn, tabela):
            raise RuntimeError(
                f"A tabela {tabela!r} não existe. Atualize o banco pelo mecanismo "
                "oficial de esquema do FazendaWEB antes de executar este script."
            )
        atuais = {r[1] for r in conn.execute(f"PRAGMA table_info({tabela})")}
        faltam = colunas - atuais
        if faltam:
            raise RuntimeError(
                f"A tabela {tabela!r} está incompleta. Colunas ausentes: "
                + ", ".join(sorted(faltam))
            )


VACAS_A_CADASTRAR = [
    "Boneca", "Cristina", "Fortuna", "Fumaça", "Gaúcha",
    "Janaúba", "Pakita", "Pituxa", "Rainha", "Sofia",
]


def localizar_lote_1(conn):
    if not tabela_existe(conn, "lote"):
        raise RuntimeError("A tabela 'lote' não existe no banco.")
    colunas = {r[1] for r in conn.execute("PRAGMA table_info(lote)")}
    coluna_nome = next((c for c in ("nome", "nome_lote", "descricao") if c in colunas), None)
    if not coluna_nome or "id" not in colunas:
        raise RuntimeError("Não foi possível identificar as colunas id/nome da tabela lote.")
    encontrados = conn.execute(
        f'SELECT id FROM lote WHERE lower(trim("{coluna_nome}")) = lower(?)',
        ("Lote 1",),
    ).fetchall()
    if len(encontrados) != 1:
        raise RuntimeError(
            f"Esperava encontrar exatamente um 'Lote 1', mas encontrei {len(encontrados)}. "
            "Nenhum cadastro foi feito."
        )
    return encontrados[0][0]


def animais_ausentes_para_cadastro(conn):
    existentes = conn.execute("SELECT id, nome FROM animais WHERE ativo = 1").fetchall()
    por_chave = defaultdict(list)
    for animal_id, nome in existentes:
        chave = ALIASES.get(normalizar(nome), normalizar(nome))
        por_chave[chave].append((animal_id, nome))
    ausentes = []
    ambiguos = []
    for nome in VACAS_A_CADASTRAR:
        chave = ALIASES.get(normalizar(nome), normalizar(nome))
        candidatos = por_chave.get(chave, [])
        if not candidatos:
            ausentes.append(nome)
        elif len(candidatos) > 1:
            ambiguos.append((nome, candidatos))
    if ambiguos:
        raise RuntimeError(f"Nomes com cadastro duplicado/ambíguo: {ambiguos}")
    return ausentes


def cadastrar_vacas_ausentes(conn, lote_id, nomes):
    colunas = {r[1] for r in conn.execute("PRAGMA table_info(animais)")}
    obrigatorios = {"brinco", "nome", "tipo", "sexo", "lote_id", "status", "ativo"}
    if not obrigatorios.issubset(colunas):
        raise RuntimeError("A tabela animais não possui todas as colunas necessárias para cadastro.")
    valores = {
        "brinco": None,
        "nome": None,
        "tipo": "Bovino",
        "sexo": "Fêmea",
        "raca": "",
        "data_nascimento": None,
        "peso_atual": None,
        "lote_id": lote_id,
        "status": "Ativo",
        "origem": "Caderno de coberturas naturais",
        "observacoes": "Cadastro mínimo para vincular cobertura natural; dados cadastrais pendentes.",
        "ativo": 1,
    }
    inserir = [c for c in valores if c in colunas]
    sql = "INSERT INTO animais (" + ", ".join('"'+c+'"' for c in inserir) + ") VALUES (" + ", ".join("?" for _ in inserir) + ")"
    for nome in nomes:
        valores["nome"] = nome
        conn.execute(sql, [valores[c] for c in inserir])


def resolver_animais(conn, nomes_planejados=()):
    linhas = conn.execute(
        "SELECT id, nome, sexo, ativo FROM animais WHERE ativo = 1"
    ).fetchall()
    por_nome = defaultdict(list)
    for animal_id, nome, sexo, ativo in linhas:
        chave = normalizar(nome)
        chave = ALIASES.get(chave, chave)
        por_nome[chave].append((animal_id, nome, sexo))

    for indice, nome in enumerate(nomes_planejados, start=1):
        chave = ALIASES.get(normalizar(nome), normalizar(nome))
        por_nome[chave].append((-indice, nome, "Fêmea"))

    resolvidos = {}
    faltantes = []
    ambiguos = []
    nomes = sorted({nome for nome, _, _ in COBERTURAS}, key=normalizar)
    for nome in nomes:
        chave = normalizar(nome)
        chave = ALIASES.get(chave, chave)
        candidatos = por_nome.get(chave, [])
        if not candidatos:
            faltantes.append(nome)
        elif len(candidatos) > 1:
            ambiguos.append((nome, candidatos))
        else:
            animal_id, nome_banco, sexo = candidatos[0]
            if normalizar(sexo) not in ("femea", "f"):
                ambiguos.append((nome, [(animal_id, nome_banco, sexo)]))
            else:
                resolvidos[nome] = (animal_id, nome_banco)
    return resolvidos, faltantes, ambiguos


def main():
    parser = argparse.ArgumentParser(
        description="Importa apenas coberturas naturais do caderno no FazendaWEB."
    )
    parser.add_argument("banco", type=Path, help="Caminho do banco SQLite da fazenda")
    parser.add_argument(
        "--aplicar", action="store_true",
        help="Grava os registros. Sem esta opção, apenas valida e mostra o plano."
    )
    args = parser.parse_args()

    if not args.banco.is_file():
        print(f"ERRO: banco não encontrado: {args.banco}", file=sys.stderr)
        return 2

    conn = sqlite3.connect(str(args.banco), timeout=20)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        exigir_esquema(conn)
        lote_id = localizar_lote_1(conn)
        ausentes = animais_ausentes_para_cadastro(conn)
        print(f"Lote de destino: Lote 1 (id={lote_id})")
        print(f"Vacas que serão cadastradas com dados mínimos: {len(ausentes)}")
        for nome in ausentes:
            print(f"  - {nome}")

        # No modo de simulação, a lista de eventos é validada estruturalmente;
        # no modo aplicar, os animais são criados dentro da mesma transação dos ciclos.
        if args.aplicar:
            conn.execute("BEGIN IMMEDIATE")
            cadastrar_vacas_ausentes(conn, lote_id, ausentes)

        resolvidos, faltantes, ambiguos = resolver_animais(
            conn, () if args.aplicar else ausentes
        )
        print(f"\nRegistros no caderno: {len(COBERTURAS)}")
        print(f"Vacas distintas: {len({x[0] for x in COBERTURAS})}")
        print(f"Vacas localizadas sem ambiguidade: {len(resolvidos)}")
        if faltantes or ambiguos:
            if args.aplicar:
                conn.rollback()
            print("\nIMPORTAÇÃO INTERROMPIDA. Há nomes ausentes ou ambíguos:")
            for nome in faltantes:
                print(f"  - Não encontrada: {nome}")
            for nome, candidatos in ambiguos:
                print(f"  - Ambígua/sexo diferente: {nome}: {candidatos}")
            return 3

        # Agrupa por vaca para que apenas a cobertura mais recente fique como
        # ciclo aberto. As anteriores ficam em status histórico neutro, sem
        # inventar diagnóstico negativo, prenhez ou parto.
        por_vaca = defaultdict(list)
        for nome, data_txt, touro in COBERTURAS:
            animal_id, nome_banco = resolvidos[nome]
            date.fromisoformat(data_txt)  # valida a data
            por_vaca[animal_id].append((nome, data_txt, touro, nome_banco))

        cfg = conn.execute(
            "SELECT valor FROM config_avisos WHERE chave = 'gestacao_dias'"
        ).fetchone() if tabela_existe(conn, "config_avisos") else None
        try:
            dias_gestacao = int(cfg[0]) if cfg else 283
        except (TypeError, ValueError):
            dias_gestacao = 283
        if not 200 <= dias_gestacao <= 320:
            raise RuntimeError(f"Configuração gestacao_dias inválida: {dias_gestacao}")

        # Pré-conferência de duplicidades e ciclos já existentes.
        novos = []
        ja_existentes = 0
        conflitos = []
        for animal_id, eventos in por_vaca.items():
            eventos.sort(key=lambda x: (x[1], x[0]))
            for pos, (nome, data_txt, touro, nome_banco) in enumerate(eventos):
                existente = conn.execute(
                    """SELECT id, tipo_cobertura, touro_texto, data_prevista_parto
                       FROM ciclos_reprodutivos
                       WHERE vaca_id = ? AND data_cobertura = ?""",
                    (animal_id, data_txt),
                ).fetchall()
                if existente:
                    if len(existente) == 1 and existente[0][1] == "monta" and (
                        (existente[0][2] or None) == touro
                    ):
                        ja_existentes += 1
                    else:
                        conflitos.append(
                            f"{nome_banco} em {data_txt}: já existe ciclo com dados diferentes/duplicados."
                        )
                    continue

                # Um evento por data; cobertura anterior fica como histórico.
                status = "coberta" if pos == len(eventos) - 1 else "historico"
                prevista = (date.fromisoformat(data_txt) + timedelta(days=dias_gestacao)).isoformat()
                obs = "Cobertura natural transcrita do caderno de campo. "
                if status == "historico":
                    obs += "Registro histórico; o caderno não informa o desfecho."
                else:
                    obs += "Cobertura mais recente encontrada no caderno; gestação não confirmada por este registro."
                novos.append((
                    animal_id, nome_banco, data_txt, touro, prevista, status, obs
                ))

        if conflitos:
            print("\nCONFLITOS encontrados (nenhum dado será gravado):")
            for item in conflitos:
                print("  - " + item)
            return 4

        print(f"\nJá existentes e idênticos: {ja_existentes}")
        print(f"Novos registros a inserir: {len(novos)}")
        print(f"Duração de gestação usada para previsão: {dias_gestacao} dias")
        print("Tipo de cobertura: monta (natural)")
        print("IA, partos, bezerros e produção de leite: NÃO serão incluídos.")

        if not args.aplicar:
            print("\nSIMULAÇÃO concluída. Nenhum dado foi gravado.")
            print("Para cadastrar as vacas no Lote 1 e importar as coberturas, execute com --aplicar.")
            return 0

        inseridos = 0
        for animal_id, nome, data_txt, touro, prevista, status, obs in novos:
            conn.execute(
                """INSERT INTO ciclos_reprodutivos
                   (vaca_id, tipo_cobertura, touro_id, touro_texto,
                    data_cobertura, data_prevista_parto, status, observacoes)
                   VALUES (?, 'monta', NULL, ?, ?, ?, ?, ?)""",
                (animal_id, touro, data_txt, prevista, status, obs),
            )
            inseridos += 1

        conn.commit()
        print(f"\nSUCESSO: {len(ausentes)} vaca(s) cadastrada(s) no Lote 1.")
        print(f"SUCESSO: {inseridos} cobertura(s) natural(is) inserida(s).")
        print(f"Já existentes preservadas: {ja_existentes}.")
        print("Nenhum backup foi criado e nenhum outro dado foi alterado.")
        return 0

    except Exception as exc:
        try:
            conn.rollback()
        except sqlite3.Error:
            pass
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
