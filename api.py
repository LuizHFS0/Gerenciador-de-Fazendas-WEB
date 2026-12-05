import sqlite3
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, HTMLResponse, JSONResponse
from starlette.background import BackgroundTask
import os
import tempfile
from datetime import datetime

import math
import unicodedata
from datetime import date, timedelta
from xml.sax.saxutils import escape as _escapar

from fastapi.staticfiles import StaticFiles
from pathlib import Path
from banco_fazenda import conectar
import configuracoes
from validacao import MOTIVOS_BAIXA
from filtro_back import ConfigFiltro, montar_filtro

from logs import registrar_log, nome_de

app = FastAPI()

FRONTEND_DIR = Path(__file__).parent / "front-end"


@app.exception_handler(404)
async def pagina_404(request, exc):
    """Mostra uma página amigável em navegações web e mantém JSON para chamadas de API."""
    aceita_html = "text/html" in request.headers.get("accept", "").lower()

    if not aceita_html:
        detalhe = getattr(exc, "detail", "O recurso solicitado não foi encontrado.")
        return JSONResponse(status_code=404, content={"detail": detalhe})

    html = """
    <!DOCTYPE html>
    <html lang="pt-BR">
    <head>
      <meta charset="UTF-8">
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <meta name="theme-color" content="#213520">
      <title>Página não encontrada | FazendaWEB</title>
      <style>
        * { box-sizing: border-box; }
        body {
          margin: 0; min-height: 100vh; display: grid; place-items: center;
          padding: 24px; background: #f3f1ea; color: #213520;
          font-family: Inter, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        }
        main {
          width: min(100%, 520px); padding: 48px 38px; text-align: center;
          background: #fff; border: 1px solid #e4e0d4; border-radius: 18px;
          box-shadow: 0 18px 55px rgba(33, 53, 32, .08);
        }
        .marca { font-size: 14px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; }
        .codigo { margin: 34px 0 8px; color: #8a5a2b; font-size: clamp(64px, 15vw, 92px); line-height: 1; font-weight: 800; }
        h1 { margin: 0 0 12px; font-size: clamp(22px, 5vw, 28px); }
        p { margin: 0 auto 28px; max-width: 360px; color: #687365; line-height: 1.65; }
        a {
          display: inline-flex; align-items: center; justify-content: center;
          min-height: 46px; padding: 0 22px; border-radius: 9px;
          background: #2f4a2b; color: #fff; text-decoration: none; font-weight: 650;
          transition: background .2s ease, transform .2s ease;
        }
        a:hover { background: #213520; transform: translateY(-1px); }
        @media (max-width: 420px) { main { padding: 38px 22px; } }
      </style>
    </head>
    <body>
      <main>
        <div class="marca">FazendaWEB</div>
        <div class="codigo">404</div>
        <h1>Não encontramos essa página</h1>
        <p>O endereço pode estar incorreto ou a página pode ter sido movida. Confira o link ou volte ao início.</p>
        <a href="/">Voltar ao início</a>
      </main>
    </body>
    </html>
    """
    return HTMLResponse(content=html, status_code=404)


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    """O navegador pede /favicon.ico sozinho (inclusive na tela de login, por isso a rota é pública)."""
    for caminho in (FRONTEND_DIR / "favicon.png", Path(__file__).parent / "favicon.png"):
        if caminho.is_file():
            return FileResponse(caminho, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
    return Response(status_code=204)                       # sem ícone: resposta vazia, sem 404 no log


@app.get("/")
def pagina_inicial():
    return FileResponse(Path(__file__).parent / "home.html")


@app.post("/api/interessados", status_code=201)
def receber_interessado(dados: dict, request: Request):
    """Recebe contato público e grava somente no banco administrativo."""
    import re
    import admin_banco
    if str(dados.get("website") or "").strip():
        return {"message": "Recebemos seu contato."}
    def campo(nome, limite, obrigatorio=False):
        valor = dados.get(nome, "")
        if not isinstance(valor, str):
            raise HTTPException(status_code=400, detail="Dados inválidos.")
        valor = valor.strip()
        if obrigatorio and not valor:
            raise HTTPException(status_code=400, detail="Preencha os campos obrigatórios.")
        if len(valor) > limite:
            raise HTTPException(status_code=400, detail="Um dos campos ultrapassou o tamanho permitido.")
        return valor
    nome, email = campo("nome", 100, True), campo("email", 254, True).lower()
    telefone, fazenda = campo("telefone", 30, True), campo("fazenda", 120)
    mensagem = campo("mensagem", 1000)
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(status_code=400, detail="Informe um e-mail válido.")
    digitos = re.sub(r"\D", "", telefone)
    if len(digitos) < 10 or len(digitos) > 15:
        raise HTTPException(status_code=400, detail="Informe um telefone com DDD.")
    admin_banco.garantir_admin_db()
    conn = admin_banco.abrir_admin()
    try:
        conn.execute(
            """INSERT INTO interessados (nome,email,telefone,fazenda,mensagem,criado_em)
               VALUES (?,?,?,?,?,?)""",
            (nome,email,telefone,fazenda,mensagem,admin_banco.agora()))
        conn.commit()
    finally:
        conn.close()
    return {"message": "Contato enviado com sucesso! Em breve entraremos em contato."}


app.mount(
    "/front-end",
    StaticFiles(directory=FRONTEND_DIR),
    name="front-end"
)


# Landing page pública da Agrofelix, independente da página inicial do FazendaWEB.
AGROFELIX_DIR = Path(__file__).parent / "agrofelix"


@app.get("/agrofelix", include_in_schema=False)
def pagina_agrofelix():
    return FileResponse(AGROFELIX_DIR / "index.html")


app.mount(
    "/agrofelix",
    StaticFiles(directory=AGROFELIX_DIR, html=True),
    name="agrofelix"
)


# Login por fazenda, sessões e proteção de TODAS as rotas (etapa 1)
from autenticacao import instalar_autenticacao, exigir_dono
instalar_autenticacao(app)

STATUS_ANIMAL = ("Ativo", "Tratamento", "Seca", "Prenha", "Abate")
STATUS_MAQUINA = ("Ativo", "Manutenção", "Encostado")
TIPOS_MOVIMENTACAO = ("Entrada", "Saída")


# ---------- Banco ----------
from banco_fazenda import conectar   # abre o banco da fazenda de quem está logado


def consultar(sql, params=()):
    conn = conectar()
    try:
        conn.row_factory = sqlite3.Row
        return [dict(l) for l in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def executar(sql, params=()):
    conn = conectar()
    try:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def _exigir_ativo(tabela, registro_id, rotulo):
    """404 se o animal/máquina não existe (ou foi excluído). "tabela" é sempre um texto fixo do código."""
    if not consultar(f"SELECT 1 FROM {tabela} WHERE id = ? AND ativo = 1", (registro_id,)):
        raise HTTPException(status_code=404, detail=f"{rotulo} não encontrado.")


def contar(tabela, onde=""):
    # "tabela" e "onde" são sempre textos fixos do código, nunca vêm da requisição
    return consultar(f"SELECT COUNT(*) AS n FROM {tabela} {onde}")[0]["n"]


# ---------- Dashboard ----------
@app.get("/dashboard")
def obter_dados_dashboard():
    return {
        "animais_ativos": contar("animais", "WHERE ativo = 1"),
        "maquinas_operacao": contar("maquinas", "WHERE status = 'Ativo' AND ativo = 1"),
        "funcionarios_ativos": contar("funcionarios", "WHERE ativo = 1"),
        "estoque_baixo": contar("estoque", "WHERE ativo = 1 AND quantidade <= estoque_minimo"),
        "animais_parceria": contar("animais", "WHERE ativo = 1 AND parceria = 1"),
    }

@app.get("/movimentacoesDashboard")
def obter_movimentacoes_dashboard():
    return consultar(
        """SELECT m.data_movimentacao, m.tipo, m.quantidade, m.responsavel, m.motivo,
                  m.observacoes, i.nome AS item
           FROM movimentacoes_estoque m
           LEFT JOIN estoque i ON i.id = m.item_id
           ORDER BY m.data_movimentacao DESC, m.id DESC LIMIT 5""")

@app.get("/obterLogsEstoque")
def obterLogsEstoque(limite: int = 5):
    limite = max(1, min(limite, 100))
    return {
        "logs": consultar(
            """
            SELECT
                l.acao,
                l.usuario_id,
                u.nome AS nome_usuario,
                l.tabela_afetada,
                l.descricao,
                l.data_hora
            FROM logs l
            LEFT JOIN usuarios u ON u.id = l.usuario_id
            WHERE l.tabela_afetada = ?
            ORDER BY l.data_hora DESC, l.id DESC
            LIMIT ?
            """,
            ("estoque", limite)
        )
    }

# ---------- Animais ----------
@app.get("/consultarAnimais")
def consultar_animais():
    sincronizar_status_reprodutivo(conectar)
    return {"animais": consultar("""
        SELECT a.id, a.brinco, a.nome, a.tipo, a.sexo, a.raca,
               a.peso_atual, a.data_nascimento, a.status,
               a.origem, a.observacoes,
               l.nome AS lote
        FROM animais a
        LEFT JOIN lote l ON l.id = a.lote_id
        WHERE a.ativo = 1
    """)}


@app.get("/consultarAnimal/{animal_id}")
def consultar_animal(animal_id: int):
    r = consultar("""SELECT a.*, l.nome AS lote,
                            m.nome AS mae_nome,
                            COALESCE(p.nome, a.pai_texto) AS pai_nome
                     FROM animais a
                     LEFT JOIN lote l ON l.id = a.lote_id
                     LEFT JOIN animais m ON m.id = a.mae_id
                     LEFT JOIN animais p ON p.id = a.pai_id
                     WHERE a.id = ? AND a.ativo = 1""", (animal_id,))
    if not r:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")
    return r[0]
CONFIG_ANIMAIS = ConfigFiltro(
    campos_busca=["a.nome", "a.brinco"],
    campos_exatos=[
        ("status", "a.status"),
        ("sexo", "a.sexo"),
        ("lote_id", "a.lote_id"),
        ("raca", "a.raca"),
    ],
    campos_ordenar={
        "nome": "a.nome",
        "data_nascimento": "a.data_nascimento",
        "peso_atual": "a.peso_atual",
    },
    ordenar_padrao="a.nome",
    coluna_ativo="a.ativo",  # prefixado porque "lote" também tem coluna "ativo"
)


@app.get("/animais")
def listar_animais(
    busca: str = None, status: str = None, sexo: str = None,
    lote_id: int = None, raca: str = None,
    ordenar: str = None, direcao: str = "asc",
    pagina: int = 1, tamanho: int = 20,
):
    sincronizar_status_reprodutivo(conectar)

    filtros = {"busca": busca, "status": status, "sexo": sexo, "lote_id": lote_id, "raca": raca}
    where_sql, order_sql, limit_sql, params, params_sem_pag = montar_filtro(
        CONFIG_ANIMAIS, filtros, ordenar, direcao, pagina, tamanho
    )

    itens = consultar(f"""
        SELECT a.id, a.brinco, a.nome, a.tipo, a.sexo, a.raca,
               a.peso_atual, a.data_nascimento, a.status,
               a.origem, a.observacoes, a.parceria,
               l.nome AS lote
        FROM animais a
        LEFT JOIN lote l ON l.id = a.lote_id
        {where_sql} {order_sql} {limit_sql}
    """, params)

    total = consultar(f"""
        SELECT COUNT(*) AS n FROM animais a
        LEFT JOIN lote l ON l.id = a.lote_id
        {where_sql}
    """, params_sem_pag)[0]["n"]

    return {"itens": itens, "total": total, "pagina": pagina, "tamanho": tamanho}


@app.post("/cadastrarAnimal", status_code=201)
def cadastrar_animal(animal: dict):
    conn = conectar()
    try:
        cursor = conn.cursor()

        # o combobox manda o NOME do lote (A, B, C); o banco guarda o lote_id
        cursor.execute("SELECT id FROM lote WHERE nome = ? AND ativo = 1", (animal.get("lote"),))
        linha_lote = cursor.fetchone()
        if linha_lote is None:
            raise HTTPException(status_code=400, detail="Lote não encontrado.")

        cursor.execute("""
            INSERT INTO animais (brinco, nome, tipo, sexo, raca, peso_atual,
                                 data_nascimento, status, lote_id, origem,
                                 observacoes, ativo)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""", (
                animal["brinco"],
                animal["nome"],
                animal["tipo"],
                animal["sexo"],
                animal.get("raca", ""),
                animal.get("peso_atual"),
                animal.get("data_nascimento"),
                animal["status"],
                linha_lote[0],
                animal.get("origem", ""),
                animal.get("observacoes", ""),
            ))
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Já existe um animal com esse brinco.")
    finally:
        conn.close()

    registrar_log("Cadastro", "animais",
                  f'Animal "{animal["nome"]}" cadastrado (brinco {animal["brinco"]})')
    return {"message": "Animal cadastrado com sucesso!"}


# "Exclui" apenas marcando ativo = 0
@app.delete("/excluirAnimal/{animal_id}")
def excluir_animal(animal_id: int):
    nome = nome_de("animais", animal_id)
    if executar("UPDATE animais SET ativo = 0 WHERE id = ? AND ativo = 1", (animal_id,)) == 0:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")

    registrar_log("Exclusão", "animais", f'Animal "{nome}" excluído')
    return {"message": "Animal excluído com sucesso!"}


# Baixa: o animal sai da fazenda por venda, abate ou morte. Continua guardado (ativo = 0) com motivo, data e observações.
@app.post("/baixaAnimal/{animal_id}")
def baixa_animal(animal_id: int, d: dict):
    motivo = d.get("motivo")
    if motivo not in MOTIVOS_BAIXA:
        raise HTTPException(status_code=400, detail="Escolha o motivo da baixa: " + ", ".join(MOTIVOS_BAIXA).lower() + ".")
    try:
        dia = date.fromisoformat(str(d.get("data")))
    except ValueError:
        raise HTTPException(status_code=400, detail="Informe a data da baixa.")
    if dia > date.today():
        raise HTTPException(status_code=400, detail="A data da baixa não pode ser no futuro.")

    animal = consultar("SELECT nome, data_nascimento FROM animais WHERE id = ? AND ativo = 1", (animal_id,))
    if not animal:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")
    nascimento = animal[0]["data_nascimento"]
    if nascimento and str(dia) < nascimento:
        raise HTTPException(status_code=400, detail="A data da baixa não pode ser anterior ao nascimento do animal.")

    obs = (d.get("observacoes") or "").strip() or None
    if executar("""UPDATE animais SET ativo = 0, baixa_motivo = ?, baixa_data = ?, baixa_observacoes = ?
                   WHERE id = ? AND ativo = 1""", (motivo, str(dia), obs, animal_id)) == 0:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")      # outra pessoa deu baixa nesse meio tempo
    registrar_log("Baixa", "animais", f'Baixa do animal "{animal[0]["nome"]}": {motivo.lower()} em {dia:%d/%m/%Y}')
    return {"message": f"Baixa registrada ({motivo.lower()})."}


@app.put("/alterarLote/{animal_id}")
def alterar_lote(animal_id: int, dados: dict):
    lote = consultar("SELECT id FROM lote WHERE nome = ? AND ativo = 1", (dados.get("lote"),))
    if not lote:
        raise HTTPException(status_code=400, detail="Lote não encontrado.")
    if executar("UPDATE animais SET lote_id = ? WHERE id = ? AND ativo = 1",
                (lote[0]["id"], animal_id)) == 0:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")

    registrar_log("Alteração", "animais",
                  f'Animal "{nome_de("animais", animal_id)}" movido para o lote {dados["lote"]}')
    return {"message": "Lote alterado!"}


@app.put("/alterarStatus/{animal_id}")
def alterar_status(animal_id: int, dados: dict):
    if dados.get("status") not in STATUS_ANIMAL:
        raise HTTPException(status_code=400, detail="Status inválido.")
    if executar("UPDATE animais SET status = ? WHERE id = ? AND ativo = 1",
                (dados["status"], animal_id)) == 0:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")

    registrar_log("Alteração", "animais",
                  f'Status do animal "{nome_de("animais", animal_id)}" alterado para {dados["status"]}')
    return {"message": "Status alterado!"}


@app.get("/pesagens/{animal_id}")
def listar_pesagens(animal_id: int):
    return {"pesagens": consultar(
        "SELECT data_pesagem, peso, observacoes FROM pesagens "
        "WHERE animal_id = ? ORDER BY data_pesagem DESC, id DESC", (animal_id,))}


@app.post("/pesagens/{animal_id}", status_code=201)
def adicionar_pesagem(animal_id: int, d: dict):
    _exigir_ativo("animais", animal_id, "Animal")
    executar("""INSERT INTO pesagens (animal_id, data_pesagem, peso, observacoes)
                VALUES (?, ?, ?, ?)""",
             (animal_id, d["data_pesagem"], d["peso"], d.get("observacoes", "")))
    # o peso atual do animal passa a ser o da pesagem mais recente
    executar("""UPDATE animais SET peso_atual = (
                    SELECT peso FROM pesagens WHERE animal_id = ?
                    ORDER BY data_pesagem DESC, id DESC LIMIT 1)
                WHERE id = ?""", (animal_id, animal_id))

    registrar_log("Registro", "pesagens",
                  f'Pesagem de {d["peso"]} kg registrada para "{nome_de("animais", animal_id)}"')
    return {"message": "Pesagem registrada!"}


@app.get("/vacinas/{animal_id}")
def listar_vacinas(animal_id: int):
    return {"vacinas": consultar(
        "SELECT vacina, data_aplicacao, proxima_dose, responsavel, observacoes FROM vacinas "
        "WHERE animal_id = ? ORDER BY data_aplicacao DESC, id DESC", (animal_id,))}


@app.post("/vacinas/{animal_id}", status_code=201)
def adicionar_vacina(animal_id: int, d: dict):
    _exigir_ativo("animais", animal_id, "Animal")
    executar("""INSERT INTO vacinas (animal_id, vacina, data_aplicacao, proxima_dose,
                                     responsavel, observacoes)
                VALUES (?, ?, ?, ?, ?, ?)""",
             (animal_id, d["vacina"], d["data_aplicacao"], d.get("proxima_dose"),
              d.get("responsavel", ""), d.get("observacoes", "")))

    registrar_log("Registro", "vacinas",
                  f'Vacina {d["vacina"]} aplicada em "{nome_de("animais", animal_id)}"')
    return {"message": "Vacina cadastrada!"}


@app.get("/consultarLotes")
def consultar_lotes():
    return {"lotes": consultar("SELECT id, nome FROM lote WHERE ativo = 1 ORDER BY nome")}


# ---------- Máquinas ----------
@app.get("/consultarMaquinas")
def consultar_maquinas():
    return {"maquinas": consultar(
        """SELECT id, nome, tipo, status, modelo, fabricante, ano, placa, horas_uso
           FROM maquinas WHERE ativo = 1""")}


@app.get("/consultarMaquina/{maquina_id}")
def consultar_maquina(maquina_id: int):
    r = consultar("SELECT * FROM maquinas WHERE id = ? AND ativo = 1", (maquina_id,))
    if not r:
        raise HTTPException(status_code=404, detail="Máquina não encontrada.")
    return r[0]


@app.post("/cadastrarMaquina", status_code=201)
def cadastrar_maquina(m: dict):
    executar("""INSERT INTO maquinas (nome, tipo, modelo, fabricante, ano, placa,
                                      horas_uso, status, observacoes, ativo)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
             (m["nome"], m.get("tipo", ""), m.get("modelo", ""), m.get("fabricante", ""),
              m.get("ano"), m.get("placa", ""), m.get("horas_uso"),
              m.get("status", "Ativo"), m.get("observacoes", "")))

    registrar_log("Cadastro", "maquinas", f'Máquina "{m["nome"]}" cadastrada')
    return {"message": "Máquina cadastrada!"}


@app.delete("/excluirMaquina/{maquina_id}")
def excluir_maquina(maquina_id: int):
    nome = nome_de("maquinas", maquina_id)
    if executar("UPDATE maquinas SET ativo = 0 WHERE id = ? AND ativo = 1", (maquina_id,)) == 0:
        raise HTTPException(status_code=404, detail="Máquina não encontrada.")

    registrar_log("Exclusão", "maquinas", f'Máquina "{nome}" excluída')
    return {"message": "Máquina excluída!"}


@app.put("/alterarStatusMaquina/{maquina_id}")
def alterar_status_maquina(maquina_id: int, dados: dict):
    if dados.get("status") not in STATUS_MAQUINA:
        raise HTTPException(status_code=400, detail="Status inválido.")
    if executar("UPDATE maquinas SET status = ? WHERE id = ? AND ativo = 1",
                (dados["status"], maquina_id)) == 0:
        raise HTTPException(status_code=404, detail="Máquina não encontrada.")

    registrar_log("Alteração", "maquinas",
                  f'Status da máquina "{nome_de("maquinas", maquina_id)}" alterado para {dados["status"]}')
    return {"message": "Status alterado!"}


@app.get("/manutencoes/{maquina_id}")
def listar_manutencoes(maquina_id: int):
    return {"manutencoes": consultar(
        """SELECT data_manutencao, tipo_manutencao, responsavel, proxima_manutencao, descricao
           FROM manutencoes WHERE maquina_id = ?
           ORDER BY data_manutencao DESC, id DESC""", (maquina_id,))}


@app.post("/manutencoes/{maquina_id}", status_code=201)
def registrar_manutencao(maquina_id: int, d: dict):
    _exigir_ativo("maquinas", maquina_id, "Máquina")
    executar("""INSERT INTO manutencoes (maquina_id, tipo_manutencao, data_manutencao,
                                         proxima_manutencao, descricao, responsavel)
                VALUES (?, ?, ?, ?, ?, ?)""",
             (maquina_id, d["tipo_manutencao"], d["data_manutencao"],
              d.get("proxima_manutencao"), d.get("descricao", ""), d.get("responsavel", "")))

    registrar_log("Manutenção", "manutencoes",
                  f'Manutenção {d["tipo_manutencao"].lower()} registrada em "{nome_de("maquinas", maquina_id)}"')
    return {"message": "Manutenção registrada!"}


# ---------- Estoque ----------
@app.get("/consultarEstoque")
def consultar_estoque():
    return {"itens": consultar(
        """SELECT id, nome, categoria, unidade, quantidade, estoque_minimo, localizacao
           FROM estoque WHERE ativo = 1""")}


@app.get("/consultarItem/{item_id}")
def consultar_item(item_id: int):
    r = consultar("SELECT * FROM estoque WHERE id = ? AND ativo = 1", (item_id,))
    if not r:
        raise HTTPException(status_code=404, detail="Item não encontrado.")
    return r[0]


@app.post("/cadastrarItem", status_code=201)
def cadastrar_item(i: dict):
    executar("""INSERT INTO estoque (nome, categoria, unidade, quantidade, estoque_minimo,
                                     localizacao, observacoes, ativo)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)""",
             (i["nome"], i.get("categoria", ""), i.get("unidade", ""), i.get("quantidade") or 0,
              i.get("estoque_minimo") or 0, i.get("localizacao", ""), i.get("observacoes", "")))

    registrar_log("Cadastro", "estoque", f'Item "{i["nome"]}" cadastrado no estoque')
    return {"message": "Item cadastrado!"}


@app.delete("/excluirItem/{item_id}")
def excluir_item(item_id: int):
    nome = nome_de("estoque", item_id)
    if executar("UPDATE estoque SET ativo = 0 WHERE id = ? AND ativo = 1", (item_id,)) == 0:
        raise HTTPException(status_code=404, detail="Item não encontrado.")

    registrar_log("Exclusão", "estoque", f'Item "{nome}" excluído do estoque')
    return {"message": "Item excluído!"}


@app.get("/movimentacoes/{item_id}")
def listar_movimentacoes(item_id: int):
    return {"movimentacoes": consultar(
        """SELECT m.data_movimentacao, m.tipo, m.quantidade, m.responsavel, m.motivo,
                  m.observacoes, l.nome AS lote
           FROM movimentacoes_estoque m
           LEFT JOIN lote l ON l.id = m.lote_id
           WHERE m.item_id = ?
           ORDER BY m.data_movimentacao DESC, m.id DESC""", (item_id,))}


@app.post("/movimentacoes/{item_id}", status_code=201)
def registrar_movimentacao(item_id: int, d: dict):
    tipo = d.get("tipo")
    if tipo not in TIPOS_MOVIMENTACAO:
        raise HTTPException(status_code=400, detail="Tipo de movimentação inválido.")
    try:
        quantidade = float(d.get("quantidade"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Quantidade inválida.")
    if quantidade <= 0:
        raise HTTPException(status_code=400, detail="A quantidade deve ser maior que zero.")

    conn = conectar()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT nome, quantidade FROM estoque WHERE id = ? AND ativo = 1", (item_id,))
        item = cursor.fetchone()
        if item is None:
            raise HTTPException(status_code=404, detail="Item não encontrado.")
        nome = item[0]

        lote_id = None
        if d.get("lote"):
            cursor.execute("SELECT id FROM lote WHERE nome = ? AND ativo = 1", (d["lote"],))
            linha = cursor.fetchone()
            if linha is None:
                raise HTTPException(status_code=400, detail="Lote não encontrado.")
            lote_id = linha[0]

        # A conta é feita DENTRO do UPDATE (um único comando atômico no SQLite): dois pedidos simultâneos
        # nunca leem o mesmo saldo, e a saída nunca deixa o estoque negativo.
        delta = quantidade if tipo == "Entrada" else -quantidade
        cursor.execute("""UPDATE estoque SET quantidade = ROUND(COALESCE(quantidade, 0) + ?, 3)
                          WHERE id = ? AND ativo = 1 AND COALESCE(quantidade, 0) + ? >= 0""",
                       (delta, item_id, delta))
        if cursor.rowcount == 0:
            cursor.execute("SELECT quantidade FROM estoque WHERE id = ? AND ativo = 1", (item_id,))
            atual = cursor.fetchone()
            if atual is None:
                raise HTTPException(status_code=404, detail="Item não encontrado.")
            raise HTTPException(status_code=400, detail=f"Estoque insuficiente (disponível: {(atual[0] or 0):g}).")

        cursor.execute("""INSERT INTO movimentacoes_estoque
                          (item_id, tipo, quantidade, data_movimentacao, responsavel, motivo,
                           observacoes, lote_id)
                          VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                       (item_id, tipo, quantidade, d["data_movimentacao"], d.get("responsavel", ""),
                        d.get("motivo", ""), d.get("observacoes", ""), lote_id))
        conn.commit()
    finally:
        conn.close()

    destino = f' (lote {d["lote"]})' if d.get("lote") else ""
    registrar_log("Movimentação", "estoque", f'{tipo} de {quantidade:g} em "{nome}"{destino}')
    return {"message": "Movimentação registrada!"}


# ---------- Funcionários ----------
@app.get("/consultarFuncionarios")
def consultar_funcionarios():
    return {"funcionarios": consultar(
        """SELECT id, nome, cpf, telefone, cargo, data_admissao
           FROM funcionarios WHERE ativo = 1""")}


@app.get("/consultarFuncionario/{funcionario_id}")
def consultar_funcionario(funcionario_id: int):
    r = consultar("SELECT * FROM funcionarios WHERE id = ? AND ativo = 1", (funcionario_id,))
    if not r:
        raise HTTPException(status_code=404, detail="Funcionário não encontrado.")
    return r[0]


# Rota antiga desligada: agora POST /cadastrarFuncionario vem de funcionarios_acesso.py (cria o funcionário e o login).
def cadastrar_funcionario_antigo(f: dict):
    cpf = "".join(c for c in (f.get("cpf") or "") if c.isdigit())   # só os dígitos
    if cpf and consultar("SELECT id FROM funcionarios WHERE cpf = ? AND ativo = 1", (cpf,)):
        raise HTTPException(status_code=409, detail="Já existe um funcionário com esse CPF.")

    executar("""INSERT INTO funcionarios (nome, cpf, telefone, endereco, cargo,
                                          data_admissao, observacoes, ativo)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)""",
             (f["nome"], cpf, f.get("telefone", ""), f.get("endereco", ""), f.get("cargo", ""),
              f.get("data_admissao"), f.get("observacoes", "")))

    registrar_log("Cadastro", "funcionarios", f'Funcionário "{f["nome"]}" cadastrado')
    return {"message": "Funcionário cadastrado!"}


@app.get("/movimentacoesFuncionario/{funcionario_id}")
def movimentacoes_funcionario(funcionario_id: int):
    r = consultar("SELECT nome FROM funcionarios WHERE id = ? AND ativo = 1", (funcionario_id,))
    if not r:
        raise HTTPException(status_code=404, detail="Funcionário não encontrado.")
    nome = r[0]["nome"]

    # junta os registros em que o campo "responsável" tem o nome do funcionário
    return {"movimentacoes": consultar(
        """SELECT * FROM (
               SELECT v.data_aplicacao AS data, 'Vacina' AS tipo,
                      v.vacina || ' em ' || COALESCE(a.nome, 'animal removido') AS descricao
               FROM vacinas v LEFT JOIN animais a ON a.id = v.animal_id
               WHERE LOWER(TRIM(v.responsavel)) = LOWER(TRIM(?))
               UNION ALL
               SELECT m.data_manutencao, 'Manutenção ' || LOWER(m.tipo_manutencao),
                      'Máquina ' || COALESCE(q.nome, 'removida')
               FROM manutencoes m LEFT JOIN maquinas q ON q.id = m.maquina_id
               WHERE LOWER(TRIM(m.responsavel)) = LOWER(TRIM(?))
               UNION ALL
               SELECT e.data_movimentacao, 'Estoque (' || e.tipo || ')',
                      printf('%g', e.quantidade) || ' de ' || COALESCE(i.nome, 'item removido')
               FROM movimentacoes_estoque e LEFT JOIN estoque i ON i.id = e.item_id
               WHERE LOWER(TRIM(e.responsavel)) = LOWER(TRIM(?))
           ) ORDER BY data DESC LIMIT 100""", (nome, nome, nome))}

# ---------- Máquinas: baixa ----------
MOTIVOS_BAIXA_MAQUINA = ("Venda", "Sucata", "Perda ou Furto")


@app.post("/baixaMaquina/{maquina_id}")
def baixa_maquina(maquina_id: int, d: dict):
    motivo = d.get("motivo")
    if motivo not in MOTIVOS_BAIXA_MAQUINA:
        raise HTTPException(status_code=400, detail="Escolha o motivo da baixa: " + ", ".join(MOTIVOS_BAIXA_MAQUINA).lower() + ".")
    try:
        dia = date.fromisoformat(str(d.get("data")))
    except ValueError:
        raise HTTPException(status_code=400, detail="Informe a data da baixa.")
    if dia > date.today():
        raise HTTPException(status_code=400, detail="A data da baixa não pode ser no futuro.")

    maquina = consultar("SELECT nome FROM maquinas WHERE id = ? AND ativo = 1", (maquina_id,))
    if not maquina:
        raise HTTPException(status_code=404, detail="Máquina não encontrada.")

    obs = (d.get("observacoes") or "").strip() or None
    if executar("""UPDATE maquinas SET ativo = 0, baixa_motivo = ?, baixa_data = ?, baixa_observacoes = ?
                   WHERE id = ? AND ativo = 1""", (motivo, str(dia), obs, maquina_id)) == 0:
        raise HTTPException(status_code=404, detail="Máquina não encontrada.")      # outra pessoa deu baixa nesse meio tempo

    registrar_log("Baixa", "maquinas", f'Baixa da máquina "{maquina[0]["nome"]}": {motivo.lower()} em {dia:%d/%m/%Y}')
    return {"message": f"Baixa registrada ({motivo.lower()})."}


# ---------- Utilitários: alertas ----------
@app.get("/alertas")
def alertas():
    cfg = configuracoes.ler()
    limite = f"date('now', 'localtime', '+{int(cfg['alerta_dias'])} day')"      # antecedência definida em Configurações
    vazio = lambda ligado, itens: itens() if ligado else []
    return {
        # só vale a aplicação mais recente de cada vacina por animal
        "vacinas": vazio(cfg["notif_vacinas"], lambda: consultar(f"""
            SELECT v.vacina, v.proxima_dose, a.nome AS animal, a.id AS animal_id
            FROM vacinas v JOIN animais a ON a.id = v.animal_id
            WHERE a.ativo = 1 AND v.proxima_dose IS NOT NULL AND v.proxima_dose <= {limite}
              AND NOT EXISTS (SELECT 1 FROM vacinas v2
                              WHERE v2.animal_id = v.animal_id
                                AND LOWER(TRIM(v2.vacina)) = LOWER(TRIM(v.vacina))
                                AND v2.data_aplicacao > v.data_aplicacao)
            ORDER BY v.proxima_dose""")),
        # só vale a manutenção mais recente de cada máquina
        "manutencoes": vazio(cfg["notif_manutencoes"], lambda: consultar(f"""
            SELECT q.nome AS maquina, q.id AS maquina_id, m.data_manutencao, m.proxima_manutencao
            FROM manutencoes m JOIN maquinas q ON q.id = m.maquina_id
            WHERE q.ativo = 1 AND m.proxima_manutencao IS NOT NULL AND m.proxima_manutencao <= {limite}
              AND NOT EXISTS (SELECT 1 FROM manutencoes m2
                              WHERE m2.maquina_id = m.maquina_id
                                AND m2.data_manutencao > m.data_manutencao)
            ORDER BY m.proxima_manutencao""")),
        "estoque": vazio(cfg["notif_estoque"], lambda: consultar("""
            SELECT id, nome, quantidade, estoque_minimo, unidade, localizacao
            FROM estoque WHERE ativo = 1 AND quantidade <= estoque_minimo
            ORDER BY nome""")),
    }


# ---------- Utilitários: gestão de lotes ----------
@app.get("/gerenciarLotes")
def gerenciar_lotes():
    return {"lotes": consultar("""
        SELECT l.id, l.nome, l.tamanho, l.localizacao, l.descricao,
               (SELECT COUNT(*) FROM animais a WHERE a.lote_id = l.id AND a.ativo = 1) AS animais
        FROM lote l WHERE l.ativo = 1 ORDER BY l.nome""")}


@app.post("/cadastrarLote", status_code=201)
def cadastrar_lote(l: dict):
    nome = (l.get("nome") or "").strip()
    if not nome:
        raise HTTPException(status_code=400, detail="Informe o nome do lote.")
    dados = (l.get("tamanho"), l.get("localizacao", ""), l.get("descricao", ""))
    try:
        # "Excluir" só desativa o lote, e o nome é único: recriar um lote desativado reativa o mesmo registro
        if executar("""UPDATE lote SET tamanho = ?, localizacao = ?, descricao = ?, ativo = 1
                       WHERE nome = ? AND ativo = 0""", (*dados, nome)) == 0:
            executar("""INSERT INTO lote (nome, tamanho, localizacao, descricao, ativo)
                        VALUES (?, ?, ?, ?, 1)""", (nome, *dados))
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Já existe um lote com esse nome.")

    registrar_log("Cadastro", "lote", f'Lote "{nome}" cadastrado')
    return {"message": "Lote cadastrado!"}


@app.put("/editarLote/{lote_id}")
def editar_lote(lote_id: int, l: dict):
    nome = (l.get("nome") or "").strip()
    if not nome:
        raise HTTPException(status_code=400, detail="Informe o nome do lote.")
    try:
        alterados = executar("""UPDATE lote SET nome = ?, tamanho = ?, localizacao = ?, descricao = ?
                                WHERE id = ? AND ativo = 1""",
                             (nome, l.get("tamanho"), l.get("localizacao", ""),
                              l.get("descricao", ""), lote_id))
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Já existe um lote com esse nome.")
    if alterados == 0:
        raise HTTPException(status_code=404, detail="Lote não encontrado.")

    registrar_log("Alteração", "lote", f'Lote "{nome}" editado')
    return {"message": "Lote atualizado!"}


@app.delete("/excluirLote/{lote_id}")
def excluir_lote(lote_id: int):
    nome = nome_de("lote", lote_id)
    n = consultar("SELECT COUNT(*) AS n FROM animais WHERE lote_id = ? AND ativo = 1", (lote_id,))[0]["n"]
    if n > 0:
        raise HTTPException(status_code=400,
                            detail=f"O lote tem {n} animal(is). Mova-os para outro lote antes de desativar.")
    if executar("UPDATE lote SET ativo = 0 WHERE id = ? AND ativo = 1", (lote_id,)) == 0:
        raise HTTPException(status_code=404, detail="Lote não encontrado.")

    registrar_log("Exclusão", "lote", f'Lote "{nome}" desativado')
    return {"message": "Lote desativado!"}

from rotas_parceria import instalar_rotas_parceria
from autorizacao_parceria import checar_permissao_parceria
instalar_rotas_parceria(app, consultar, executar, conectar, registrar_log, checar_permissao_parceria)

from rotas_bezerros import instalar_rotas_bezerros, sincronizar_status_reprodutivo
instalar_rotas_bezerros(app, consultar, executar, conectar, registrar_log)


# ---------- Utilitários: backup ----------
@app.get("/backup")
def backup():
    exigir_dono()
    origem = conectar()
    fd, caminho = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    destino = sqlite3.connect(caminho)
    try:
        origem.backup(destino)      # cópia consistente, mesmo com o banco em uso
    finally:
        destino.close()
        origem.close()

    registrar_log("Backup", "banco", "Backup do banco gerado")
    nome = f"backup-{datetime.now():%Y-%m-%d_%H-%M}.db"
    return FileResponse(caminho, filename=nome, media_type="application/octet-stream",
                        background=BackgroundTask(os.remove, caminho))   # apaga a cópia temporária


# ---------- Fazenda e logs ----------
@app.get("/detalhesFazenda")
def detalhes_fazenda():
    fazenda = consultar("SELECT * FROM fazenda ORDER BY id LIMIT 1")
    return {
        "fazenda": fazenda[0] if fazenda else None,
        "totais": {
            "animais": contar("animais", "WHERE ativo = 1"),
            "funcionarios": contar("funcionarios", "WHERE ativo = 1"),
            "maquinas": contar("maquinas", "WHERE ativo = 1"),
            "produtos": contar("estoque", "WHERE ativo = 1"),
            "lotes": contar("lote", "WHERE ativo = 1"),
        },
    }


@app.get("/ultimosLogs")
def ultimos_logs(limite: int = 5):
    return {"logs": consultar(
        """SELECT l.data_hora, l.acao, l.tabela_afetada, l.descricao, u.nome AS usuario
           FROM logs l LEFT JOIN usuarios u ON u.id = l.usuario_id
           ORDER BY l.data_hora DESC, l.id DESC LIMIT ?""", (limite,))}

TURNO_MANHA = "Manhã"
TURNO_TARDE = "Tarde"

# vaca em produção: fêmea do tipo Leite e ativa (as secas são tiradas só no lançamento)
# LIKE ignora maiúscula; "F%" aceita Fêmea, Femea ou F
_VACAS_LEITE = "a.ativo = 1 AND a.sexo LIKE 'F%' AND a.tipo LIKE 'Leite'"


# a coluna producao_leite.responsavel agora é criada por esquema_fazenda.garantir_esquema


# ---------- Auxiliares do leite ----------
def _chave_alfabetica(texto):
    # ordem alfabética que ignora acento e maiúscula (Ângela vem antes de Bela)
    sem_acento = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in sem_acento if unicodedata.category(c) != "Mn").lower()


def _data_valida(texto):
    try:
        return datetime.strptime(texto or "", "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="Data inválida.")


def _validar_dias(dias):
    if not 1 <= dias <= 365:
        raise HTTPException(status_code=400, detail="Período inválido.")


def _br(d):
    return d.strftime("%d/%m/%Y")


def _litros_br(valor):
    return f"{valor:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _lote_por_nome(nome):
    r = consultar("SELECT id FROM lote WHERE nome = ? AND ativo = 1", (nome,))
    if not r:
        raise HTTPException(status_code=400, detail="Lote não encontrado.")
    return r[0]["id"]


def _vacas_aptas(lote_id):
    return consultar(f"""SELECT a.id, a.nome, a.brinco FROM animais a
                         WHERE a.lote_id = ? AND {_VACAS_LEITE}
                           AND COALESCE(a.status, '') <> 'Seca'""", (lote_id,))


def _validar_data_opcional(data):
    """Valida uma data opcional vinda de querystring (string "" = sem filtro de data exata)."""
    if not data:
        return ""
    d = _data_valida(data)
    if d > date.today():
        raise HTTPException(status_code=400, detail="A data não pode ser futura.")
    return d.isoformat()


def _resumo_leite(dias, lote="", data=""):
    if data:
        condicao_data = "p.data_producao = ?"
        params = [data]
    else:
        condicao_data = "p.data_producao BETWEEN date('now', 'localtime', ?) AND date('now', 'localtime')"
        params = [f"-{dias - 1} day"]
    filtro = ""
    if lote:
        filtro = "AND l.nome = ?"
        params.append(lote)
    return consultar(f"""
        SELECT COALESCE(SUM(p.litros), 0) AS litros,
               COUNT(DISTINCT p.data_producao) AS dias_medidos,
               COUNT(DISTINCT p.animal_id) AS vacas
        FROM producao_leite p
        JOIN animais a ON a.id = p.animal_id
        LEFT JOIN lote l ON l.id = a.lote_id
        WHERE a.ativo = 1
          AND {condicao_data}
          {filtro}""", params)[0]


def _producao_por_vaca(lote, dias, ordem, data=""):
    if data:
        condicao_data = "p.data_producao = ?"
        params = [data]
    else:
        _validar_dias(dias)
        condicao_data = "p.data_producao BETWEEN date('now', 'localtime', ?) AND date('now', 'localtime')"
        params = [f"-{dias - 1} day"]
    filtro = ""
    if lote:
        filtro = "AND l.nome = ?"
        params.append(lote)

    vacas = consultar(f"""
        SELECT a.id, a.nome, a.brinco, a.status, l.nome AS lote,
               COALESCE(SUM(CASE WHEN p.turno = '{TURNO_MANHA}' THEN p.litros END), 0) AS manha,
               COALESCE(SUM(CASE WHEN p.turno = '{TURNO_TARDE}' THEN p.litros END), 0) AS tarde,
               COALESCE(SUM(p.litros), 0) AS total
        FROM animais a
        LEFT JOIN lote l ON l.id = a.lote_id
        LEFT JOIN producao_leite p
               ON p.animal_id = a.id
              AND {condicao_data}
        WHERE {_VACAS_LEITE} {filtro}
        GROUP BY a.id""", params)

    for v in vacas:
        for campo in ("manha", "tarde", "total"):
            v[campo] = round(v[campo], 2)

    if ordem == "maior":
        vacas.sort(key=lambda v: (-v["total"], _chave_alfabetica(v["nome"])))
    else:
        vacas.sort(key=lambda v: _chave_alfabetica(v["nome"]))
    return vacas


# ---------- Leite: painel ----------
@app.get("/dashboardLeite")
def dashboard_leite(dias: int = 30):
    _validar_dias(dias)
    hoje = consultar("""SELECT COALESCE(SUM(p.litros), 0) AS litros
                        FROM producao_leite p JOIN animais a ON a.id = p.animal_id
                        WHERE a.ativo = 1 AND p.data_producao = date('now', 'localtime')""")[0]["litros"]
    resumo = _resumo_leite(dias)
    vacas = _producao_por_vaca("", dias, "maior")
    media = resumo["litros"] / resumo["dias_medidos"] if resumo["dias_medidos"] else 0

    return {
        "dias": dias,
        "litros_hoje": round(hoje, 2),
        "litros_periodo": round(resumo["litros"], 2),
        "media_diaria": round(media, 2),
        "vacas_produzindo": resumo["vacas"],
        "top5": [v for v in vacas if v["total"] > 0][:5],
    }


# ---------- Leite: lançamento ----------
@app.get("/vacasDoLote/{lote}")
def vacas_do_lote(lote: str, data: str):
    _data_valida(data)
    lote_id = _lote_por_nome(lote)
    vacas = _vacas_aptas(lote_id)

    # o que já foi lançado nessa data aparece preenchido
    lancados = {(r["animal_id"], r["turno"]): r["litros"] for r in consultar(
        "SELECT animal_id, turno, litros FROM producao_leite WHERE data_producao = ?", (data,))}
    for v in vacas:
        v["manha"] = lancados.get((v["id"], TURNO_MANHA))
        v["tarde"] = lancados.get((v["id"], TURNO_TARDE))

    vacas.sort(key=lambda v: _chave_alfabetica(v["nome"]))

    # fêmeas do lote que ficaram de fora, para a tela explicar o motivo
    ids_aptas = {v["id"] for v in vacas}
    animais = consultar("SELECT id, nome, sexo, tipo FROM animais WHERE lote_id = ? AND ativo = 1",
                        (lote_id,))
    ignoradas = []
    for a in animais:
        if a["id"] in ids_aptas or not (a["sexo"] or "").upper().startswith("F"):
            continue
        if (a["tipo"] or "").lower() != "leite":
            motivo = f"tipo {a['tipo'] or 'não informado'}"
        else:
            motivo = "vaca seca"
        ignoradas.append({"nome": a["nome"], "motivo": motivo})

    return {"vacas": vacas, "ignoradas": ignoradas, "total_animais": len(animais)}


@app.post("/registrarProducaoLeite", status_code=201)
def registrar_producao_leite(d: dict):
    data = _data_valida(d.get("data"))
    if data > date.today():
        raise HTTPException(status_code=400, detail="A data não pode ser futura.")

    responsavel = (d.get("responsavel") or "").strip()
    if not responsavel:
        raise HTTPException(status_code=400, detail="Informe o responsável pela medição.")

    lote = d.get("lote")
    permitidas = {v["id"] for v in _vacas_aptas(_lote_por_nome(lote))}

    registros = []   # (animal_id, turno, litros)
    for m in d.get("medicoes") or []:
        animal_id = m.get("animal_id")
        if animal_id not in permitidas:
            raise HTTPException(status_code=400,
                                detail=f"O animal {animal_id} não é uma vaca em produção do lote {lote}.")
        for turno, chave in ((TURNO_MANHA, "manha"), (TURNO_TARDE, "tarde")):
            bruto = m.get(chave)
            if bruto is None or bruto == "":
                continue    # campo vazio = não medido, não grava nada
            try:
                litros = float(bruto)
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="Há um valor de leite inválido.")
            if not math.isfinite(litros) or litros < 0:
                raise HTTPException(status_code=400, detail="O leite não pode ser negativo.")
            registros.append((animal_id, turno, round(litros, 2)))

    if not registros:
        raise HTTPException(status_code=400, detail="Preencha ao menos um valor de leite.")

    conn = conectar()
    try:
        cursor = conn.cursor()
        for animal_id, turno, litros in registros:
            cursor.execute("""SELECT id FROM producao_leite
                              WHERE animal_id = ? AND data_producao = ? AND turno = ?""",
                           (animal_id, data.isoformat(), turno))
            existente = cursor.fetchone()
            if existente:
                cursor.execute("UPDATE producao_leite SET litros = ?, responsavel = ? WHERE id = ?",
                               (litros, responsavel, existente[0]))
            else:
                cursor.execute("""INSERT INTO producao_leite
                                  (animal_id, data_producao, litros, turno, responsavel)
                                  VALUES (?, ?, ?, ?, ?)""",
                               (animal_id, data.isoformat(), litros, turno, responsavel))
        conn.commit()
    finally:
        conn.close()

    registrar_log("Registro", "producao_leite",
                  f"Produção de leite do lote {lote} registrada em {_br(data)} "
                  f"({len(registros)} lançamentos, responsável {responsavel})")
    return {"message": "Produção registrada!", "registros": len(registros)}


# ---------- Leite: tabela ----------
@app.get("/consultarProducaoLeite")
def consultar_producao_leite(lote: str = "", dias: int = 30, ordem: str = "alfabetica", data: str = ""):
    data_iso = _validar_data_opcional(data)
    return {"vacas": _producao_por_vaca(lote, dias, ordem, data_iso)}


# ---------- Leite: datas com lançamento (para o filtro por data específica) ----------
@app.get("/datasProducaoLeite")
def datas_producao_leite(lote: str = ""):
    filtro = ""
    params = []
    if lote:
        filtro = "AND l.nome = ?"
        params.append(lote)
    linhas = consultar(f"""
        SELECT DISTINCT p.data_producao AS data
        FROM producao_leite p
        JOIN animais a ON a.id = p.animal_id
        LEFT JOIN lote l ON l.id = a.lote_id
        WHERE a.ativo = 1 {filtro}
        ORDER BY p.data_producao DESC""", params)
    return {"datas": [r["data"] for r in linhas]}


# ---------- Leite: histórico de uma vaca (seção na página do animal) ----------
@app.get("/producaoLeiteAnimal/{animal_id}")
def producao_leite_animal(animal_id: int, dias: int = 30):
    _validar_dias(dias)
    animal = consultar("SELECT id, nome, sexo, tipo FROM animais WHERE id = ? AND ativo = 1", (animal_id,))
    if not animal:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")
    animal = animal[0]
    eh_vaca_leite = (animal["sexo"] or "").upper().startswith("F") and (animal["tipo"] or "").lower() == "leite"

    registros = consultar("""
        SELECT data_producao,
               COALESCE(SUM(CASE WHEN turno = ? THEN litros END), 0) AS manha,
               COALESCE(SUM(CASE WHEN turno = ? THEN litros END), 0) AS tarde
        FROM producao_leite
        WHERE animal_id = ?
          AND data_producao BETWEEN date('now', 'localtime', ?) AND date('now', 'localtime')
        GROUP BY data_producao
        ORDER BY data_producao DESC
    """, (TURNO_MANHA, TURNO_TARDE, animal_id, f"-{dias - 1} day"))
    for r in registros:
        r["manha"] = round(r["manha"], 2)
        r["tarde"] = round(r["tarde"], 2)
        r["total"] = round(r["manha"] + r["tarde"], 2)

    return {
        "eh_vaca_leite": eh_vaca_leite,
        "dias": dias,
        "registros": registros,
        "total_periodo": round(sum(r["total"] for r in registros), 2),
    }


# ---------- Leite: relatório em PDF ----------
@app.get("/relatorioLeite")
def relatorio_leite(lote: str = "", dias: int = 30, ordem: str = "maior", data: str = ""):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError:
        raise HTTPException(status_code=500,
                            detail="Instale a biblioteca reportlab (pip install reportlab) para gerar o PDF.")

    data_iso = _validar_data_opcional(data)
    vacas = _producao_por_vaca(lote, dias, ordem, data_iso)
    resumo = _resumo_leite(dias, lote, data_iso)
    media = resumo["litros"] / resumo["dias_medidos"] if resumo["dias_medidos"] else 0
    ranking = sorted((v for v in vacas if v["total"] > 0),
                     key=lambda v: (-v["total"], _chave_alfabetica(v["nome"])))[:5]

    if data_iso:
        periodo = f"dia {_br(date.fromisoformat(data_iso))}"
    else:
        hoje = date.today()
        inicio = hoje - timedelta(days=dias - 1)
        periodo = f"hoje ({_br(hoje)})" if dias == 1 else f"{_br(inicio)} a {_br(hoje)} ({dias} dias)"
    escopo = f"lote {_escapar(lote)}" if lote else "todos os lotes"

    verde = colors.HexColor("#2f4a2b")
    palha = colors.HexColor("#e9e4d2")
    linha = colors.HexColor("#dcd8c8")
    suave = colors.HexColor("#6a7468")

    base = getSampleStyleSheet()
    s_titulo = ParagraphStyle("titulo", parent=base["Title"], alignment=0, fontSize=20,
                              textColor=verde, spaceAfter=4)
    s_sub = ParagraphStyle("sub", parent=base["Normal"], fontSize=10, leading=14, textColor=suave)
    s_h2 = ParagraphStyle("h2", parent=base["Heading2"], fontSize=13, textColor=verde,
                          spaceBefore=16, spaceAfter=6)
    s_cel = ParagraphStyle("cel", parent=base["Normal"], fontSize=9, leading=11)

    def tabela(dados, larguras, direita_a_partir, total=False):
        t = Table(dados, colWidths=[l * cm for l in larguras], repeatRows=1)
        estilo = [
            ("BACKGROUND", (0, 0), (-1, 0), verde),
            ("TEXTCOLOR", (0, 0), (-1, 0), palha),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f5ec")]),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, linha),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (direita_a_partir, 0), (-1, -1), "RIGHT"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
        if total:
            estilo += [("BACKGROUND", (0, -1), (-1, -1), palha),
                       ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]
        t.setStyle(TableStyle(estilo))
        return t

    cfg = configuracoes.ler()
    nome_fazenda = cfg["nome_fazenda"] or "Gerenciador de Fazendas"
    elementos = []
    logo = configuracoes.logo_bytes() if cfg["relatorio_logo"] else None
    if logo:
        try:
            from io import BytesIO
            from reportlab.lib.utils import ImageReader
            from reportlab.platypus import Image as ImagemPdf
            largura, altura = ImageReader(BytesIO(logo[1])).getSize()
            fator = min(5 * cm / largura, 1.8 * cm / altura)
            imagem = ImagemPdf(BytesIO(logo[1]), width=largura * fator, height=altura * fator)
            imagem.hAlign = "LEFT"
            elementos += [imagem, Spacer(1, 6)]
        except Exception:
            pass                                          # logotipo ilegível nunca impede o relatório
    elementos += [
        Paragraph("Relatório de produção de leite", s_titulo),
        Paragraph(f"Fazenda: {_escapar(nome_fazenda)}<br/>Período: {periodo}<br/>Abrangência: {escopo}<br/>"
                  f"Gerado em {datetime.now():%d/%m/%Y} às {datetime.now():%H:%M}", s_sub),
        Paragraph("Resumo", s_h2),
        tabela([["Indicador", "Valor"],
                ["Total produzido", f"{_litros_br(resumo['litros'])} L"],
                ["Média por dia com medição", f"{_litros_br(media)} L"],
                ["Dias com medição", str(resumo["dias_medidos"])],
                ["Vacas que produziram", str(resumo["vacas"])]],
               [9, 8], 1),
        Paragraph("As 5 vacas que mais produziram", s_h2),
    ]

    if ranking:
        elementos.append(tabela(
            [["Posição", "Vaca", "Lote", "Total"]] +
            [[str(i), Paragraph(_escapar(v["nome"]), s_cel), v["lote"] or "-", f"{_litros_br(v['total'])} L"]
             for i, v in enumerate(ranking, 1)],
            [2, 8, 3, 4], 3))
    else:
        elementos.append(Paragraph("Nenhuma produção registrada no período.", s_sub))

    elementos.append(Paragraph("Produção por vaca", s_h2))
    if vacas:
        soma_manha = sum(v["manha"] for v in vacas)
        soma_tarde = sum(v["tarde"] for v in vacas)
        linhas = [["Vaca", "Brinco", "Lote", "Status", "Manhã", "Tarde", "Total"]]
        for v in vacas:
            linhas.append([Paragraph(_escapar(v["nome"]), s_cel), v["brinco"] or "-", v["lote"] or "-",
                           v["status"] or "-", _litros_br(v["manha"]), _litros_br(v["tarde"]),
                           _litros_br(v["total"])])
        linhas.append(["Total", "", "", "", _litros_br(soma_manha), _litros_br(soma_tarde),
                       _litros_br(soma_manha + soma_tarde)])
        elementos.append(tabela(linhas, [4.6, 2.2, 1.8, 2.4, 2.0, 2.0, 2.0], 4, total=True))
    else:
        elementos.append(Paragraph("Nenhuma vaca encontrada para o filtro escolhido.", s_sub))

    def rodape(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(suave)
        canvas.drawString(2 * cm, 1.2 * cm, nome_fazenda[:80])
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Página {doc.page}")
        canvas.restoreState()

    fd, caminho = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)
    SimpleDocTemplate(caminho, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                      topMargin=2 * cm, bottomMargin=2 * cm,
                      title="Relatório de produção de leite").build(
        elementos, onFirstPage=rodape, onLaterPages=rodape)

    nome = f"relatorio-leite-{datetime.now():%Y-%m-%d_%H-%M}.pdf"
    return FileResponse(caminho, filename=nome, media_type="application/pdf",
                        background=BackgroundTask(os.remove, caminho))   # apaga o arquivo temporário