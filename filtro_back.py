"""
Utilitário genérico de filtros para os endpoints da API (FastAPI + sqlite3).

Cada endpoint de listagem declara um ConfigFiltro dizendo:
- quais colunas SQL aceitam busca textual (campos_busca)
- quais parâmetros viram igualdade exata, e pra qual coluna SQL cada um aponta
  (campos_exatos, como tuplas (chave_do_parametro, coluna_sql))
- quais parâmetros podem ordenar, e pra qual coluna cada um aponta
  (campos_ordenar, como um dict {chave_do_parametro: coluna_sql})
- a coluna usada no filtro fixo de "só itens ativos" (coluna_ativo)

Separar a "chave" (o nome que vem na URL, ex: "status") da "coluna" (o nome
real no SQL, ex: "a.status") resolve o problema de colunas ambíguas quando
a query faz JOIN com outra tabela que tem uma coluna de mesmo nome
(ex: "animais" e "lote" têm as duas uma coluna "ativo").
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ConfigFiltro:
    campos_busca: list              # colunas SQL usadas com LIKE no parâmetro "busca", ex: ["a.nome", "a.brinco"]
    campos_exatos: list             # tuplas (chave_parametro, coluna_sql), ex: [("status", "a.status")]
    campos_ordenar: dict            # {chave_parametro: coluna_sql}, ex: {"nome": "a.nome"}
    ordenar_padrao: Optional[str] = None   # coluna SQL usada quando "ordenar" não foi informado ou é inválido
    campos_data: list = field(default_factory=list)  # tuplas (chave_parametro, coluna_sql) p/ intervalos de data
    coluna_ativo: Optional[str] = "ativo"  # coluna do filtro fixo "= 1"; prefixe com alias se houver JOIN ambíguo


def montar_filtro(config: ConfigFiltro, filtros: dict, ordenar=None, direcao="asc", pagina=1, tamanho=20):
    """
    Monta WHERE / ORDER BY / LIMIT de forma segura (tudo com placeholders "?").

    Retorna: (where_sql, order_sql, limit_sql, params_com_paginacao, params_sem_paginacao)
    - use params_com_paginacao na query principal (SELECT ... LIMIT ...)
    - use params_sem_paginacao na query de COUNT(*) (sem LIMIT/OFFSET)
    """
    condicoes = []
    params = []

    # 1. Busca textual (LIKE em várias colunas, unidas com OR)
    busca = filtros.get("busca")
    if busca:
        partes = [f"{coluna} LIKE ? COLLATE NOCASE" for coluna in config.campos_busca]
        condicoes.append(f"({' OR '.join(partes)})")
        params.extend([f"%{busca}%"] * len(config.campos_busca))

    # 2. Igualdade exata (status, sexo, lote_id, raça, etc.)
    for chave, coluna in config.campos_exatos:
        valor = filtros.get(chave)
        if valor not in (None, ""):
            condicoes.append(f"{coluna} = ?")
            params.append(valor)

    # 3. Intervalos de data (chave_de / chave_ate)
    for chave, coluna in config.campos_data:
        de = filtros.get(f"{chave}_de")
        ate = filtros.get(f"{chave}_ate")
        if de:
            condicoes.append(f"{coluna} >= ?")
            params.append(de)
        if ate:
            condicoes.append(f"{coluna} <= ?")
            params.append(ate)

    # 4. Só itens ativos (coluna com prefixo de tabela quando há JOIN ambíguo)
    if config.coluna_ativo:
        condicoes.append(f"{config.coluna_ativo} = 1")

    where_sql = f"WHERE {' AND '.join(condicoes)}" if condicoes else ""

    # 5. Ordenação — whitelist via dict, nunca aceita nome de coluna vindo direto da URL
    coluna_ordenar = config.campos_ordenar.get(ordenar) if ordenar else None
    if not coluna_ordenar:
        coluna_ordenar = config.ordenar_padrao
    direcao_sql = "DESC" if direcao == "desc" else "ASC"
    order_sql = f"ORDER BY {coluna_ordenar} {direcao_sql}" if coluna_ordenar else ""

    # 6. Paginação
    offset = (max(pagina, 1) - 1) * tamanho
    params_sem_paginacao = list(params)
    params_com_paginacao = params + [tamanho, offset]
    limit_sql = "LIMIT ? OFFSET ?"

    return where_sql, order_sql, limit_sql, params_com_paginacao, params_sem_paginacao