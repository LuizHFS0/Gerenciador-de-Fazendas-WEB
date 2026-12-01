import sqlite3
CAMINHO_BANCO = "dados/fazendas/1.db"

conexao = sqlite3.connect(CAMINHO_BANCO)
cursor = conexao.cursor()

tabelas = cursor.execute("""
    SELECT name
    FROM sqlite_master
    WHERE type = 'table'
    AND name NOT LIKE 'sqlite_%'
""").fetchall()

for (tabela,) in tabelas:
    print(f"\n{'=' * 40}")
    print(f"TABELA: {tabela}")
    print('=' * 40)

    colunas = cursor.execute(
        f'PRAGMA table_info("{tabela}")'
    ).fetchall()

    for coluna in colunas:
        print(f"Nome: {coluna[1]} | Tipo: {coluna[2]}")

    chaves = cursor.execute(
        f'PRAGMA foreign_key_list("{tabela}")'
    ).fetchall()

    for chave in chaves:
        print(f"Chave estrangeira: {chave}")

conexao.close()
