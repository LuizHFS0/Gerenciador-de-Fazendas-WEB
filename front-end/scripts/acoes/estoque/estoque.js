const API = "";   // mesma origem: a API e o front saem do mesmo servidor
const itens = [];
let selecionadoId = null;

const $ = id => document.getElementById(id);

function formatarNumero(n) {
  if (n === null || n === undefined || n === "") return "-";
  return Number(n).toLocaleString("pt-BR");
}

function normalizar(texto) {
  return String(texto ?? "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

// ---------- Resumo ----------
const indTotalItens = $("indTotalItens");
const indAbaixoMinimo = $("indAbaixoMinimo");
const indCategorias = $("indCategorias");
const indLocalizacoes = $("indLocalizacoes");
const erroResumo = $("erroResumo");

function mostrarErroResumo(mensagem) {
  erroResumo.textContent = mensagem;
  erroResumo.hidden = false;
}

function atualizarResumo() {
  const categorias = new Set();
  const localizacoes = new Set();
  let abaixoMinimo = 0;

  itens.forEach(i => {
    if (Number(i.quantidade) <= Number(i.estoque_minimo)) abaixoMinimo++;
    if (i.categoria) categorias.add(normalizar(i.categoria));
    if (i.localizacao) localizacoes.add(normalizar(i.localizacao));
  });

  indTotalItens.textContent = itens.length;
  indAbaixoMinimo.textContent = abaixoMinimo;
  indCategorias.textContent = categorias.size;
  indLocalizacoes.textContent = localizacoes.size;
}

// ---------- Carregar e desenhar ----------
async function carregarItens() {
  try {
    const resposta = await fetch(`${API}/consultarEstoque`);
    if (!resposta.ok) throw new Error(`Erro ${resposta.status}`);
    const dados = await resposta.json();
    itens.length = 0;
    itens.push(...dados.itens);
  } catch (erro) {
    console.error("Falha ao carregar o estoque:", erro);
    mostrarErroResumo("Não foi possível carregar o resumo.");
  }
  atualizarResumo();
  desenharTabela();
}

function desenharTabela() {
  const termo = normalizar($("busca").value.trim());
  const lista = itens.filter(i =>
    !termo || normalizar(`${i.nome} ${i.categoria} ${i.localizacao}`).includes(termo)
  );

  $("corpoTabela").innerHTML = "";

  if (lista.length === 0) {
    $("corpoTabela").innerHTML = '<tr><td class="vazio" colspan="7">Nenhum item encontrado.</td></tr>';
    return;
  }

  lista.forEach(i => {
    const tr = document.createElement("tr");
    if (i.id === selecionadoId) tr.classList.add("selecionada");
    tr.title = "Dois cliques para ver as informações";

    const valores = [i.id, i.nome, i.categoria, i.unidade, formatarNumero(i.quantidade),
                     formatarNumero(i.estoque_minimo), i.localizacao];
    valores.forEach((valor, posicao) => {
      const td = document.createElement("td");
      td.textContent = valor || "-";
      // quantidade no mínimo ou abaixo: destaque
      if (posicao === 4 && Number(i.quantidade) <= Number(i.estoque_minimo)) td.classList.add("baixo");
      tr.appendChild(td);
    });

    tr.addEventListener("click", () => {
      selecionadoId = i.id;
      desenharTabela();
    });
    tr.addEventListener("dblclick", () => {
      window.location.href = `item.html?id=${i.id}`;
    });
    $("corpoTabela").appendChild(tr);
  });
}

// ---------- Pesquisar ----------
$("btnPesquisar").addEventListener("click", desenharTabela);
$("busca").addEventListener("keydown", e => {
  if (e.key === "Enter") desenharTabela();
});

// ---------- Cadastrar ----------
$("btnCadastrar").addEventListener("click", () => {
  window.location.href = "cadastrar-item.html";
})


// ---------- Fechar modais ----------
document.querySelectorAll("[data-fechar]").forEach(botao => {
  botao.addEventListener("click", () => $(botao.dataset.fechar).close());
});

carregarItens();