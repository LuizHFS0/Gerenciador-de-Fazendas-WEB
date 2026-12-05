"""
Migração: adiciona as colunas de baixa (baixa_motivo, baixa_data, baixa_observacoes)
na tabela "maquinas" de cada banco de fazenda dentro de dados/fazendas/*.db.

- Só mexe em bancos que realmente têm a tabela "maquinas" (não toca em admin.db/superadmin.db).
- Só adiciona cada coluna se ela ainda não existir (pode rodar quantas vezes quiser, sem erro).
- Mostra no final um resumo do que foi feito em cada banco.

Como rodar (a partir da raiz do projeto, onde fica a pasta "dados"):
    python migrar_baixa_maquinas.py
"""

import sqlite3
from pathlib import Path

PASTA_FAZENDAS = Path(__file__).parent / "dados" / "fazendas"

COLUNAS_NOVAS = {
    "baixa_motivo": "TEXT",
    "baixa_data": "TEXT",
    "baixa_observacoes": "TEXT",
}


def colunas_existentes(conn, tabela):
    cursor = conn.execute(f"PRAGMA table_info({tabela})")
    return {linha[1] for linha in cursor.fetchall()}  # linha[1] = nome da coluna


def tabela_existe(conn, tabela):
    r = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabela,)
    ).fetchone()
    return r is not None


def migrar_banco(caminho_db):
    conn = sqlite3.connect(caminho_db)
    try:
        if not tabela_existe(conn, "maquinas"):
            return "ignorado (sem tabela 'maquinas')"

        existentes = colunas_existentes(conn, "maquinas")
        adicionadas = []

        for coluna, tipo in COLUNAS_NOVAS.items():
            if coluna not in existentes:
                conn.execute(f"ALTER TABLE maquinas ADD COLUMN {coluna} {tipo}")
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