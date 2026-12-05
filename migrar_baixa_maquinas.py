
"""
Migração: adiciona as colunas de baixa
(baixa_motivo, baixa_data, baixa_observacoes)
na tabela "maquinas" de cada banco de fazenda.

Utiliza caminhos.pasta_fazendas(), respeitando
FAZENDAWEB_DADOS configurado no ambiente.
"""

import sqlite3
import caminhos

PASTA_FAZENDAS = caminhos.pasta_fazendas()

COLUNAS_NOVAS = {
    "baixa_motivo": "TEXT",
    "baixa_data": "TEXT",
    "baixa_observacoes": "TEXT",
}


def colunas_existentes(conn, tabela):
    cursor = conn.execute(f"PRAGMA table_info({tabela})")
    return {linha[1] for linha in cursor.fetchall()}


def tabela_existe(conn, tabela):
    resultado = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (tabela,)
    ).fetchone()

    return resultado is not None


def migrar_banco(caminho_db):
    conn = sqlite3.connect(caminho_db)

    try:
        if not tabela_existe(conn, "maquinas"):
            return "ignorado (sem tabela 'maquinas')"

        existentes = colunas_existentes(conn, "maquinas")
        adicionadas = []

        for coluna, tipo in COLUNAS_NOVAS.items():
            if coluna not in existentes:
                conn.execute(
                    f"ALTER TABLE maquinas ADD COLUMN {coluna} {tipo}"
                )
                adicionadas.append(coluna)

        conn.commit()

        if adicionadas:
            return f"colunas adicionadas: {', '.join(adicionadas)}"

        return "já estava em dia (nenhuma coluna faltando)"

    finally:
        conn.close()


def main():
    if not PASTA_FAZENDAS.is_dir():
        print(f"Pasta não encontrada: {PASTA_FAZENDAS}")
        return

    bancos = sorted(PASTA_FAZENDAS.glob("*.db"))

    if not bancos:
        print(f"Nenhum arquivo .db encontrado em {PASTA_FAZENDAS}")
        return

    print(f"Encontrados {len(bancos)} banco(s) em {PASTA_FAZENDAS}:\n")

    for caminho in bancos:
        resultado = migrar_banco(caminho)
        print(f"  {caminho.name}: {resultado}")

    print("\nConcluído.")


if __name__ == "__main__":
    main()
