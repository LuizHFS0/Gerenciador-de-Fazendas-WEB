const animais = [];

async function carregarAnimais() {
  try {
    await FW_CONFIG.pronto;
    const resposta = await fetch("/consultarAnimais");
    if (!resposta.ok) throw new Error(`Erro ${resposta.status}`);

    const dados = await resposta.json();

    animais.length = 0;
    animais.push(...dados.animais.map(a => ({
      id: a.id,
      brinco: a.brinco,
      nome: a.nome,
      tipo: a.tipo,
      sexo: a.sexo,
      peso: a.peso_atual ?? a.peso,
      raca: a.raca,
      origem: a.origem,
      nascimento: a.data_nascimento ?? a.nascimento,
      status: a.status,
      lote: a.lote ?? a.lote_id,
      observacoes: a.observacoes,
      parceria: a.parceria
    })));
  } catch (erro) {
    console.error("Falha ao carregar animais:", erro);
    mostrarErroResumo("Não foi possível carregar o resumo.");
  }
  atualizarResumo();
  desenharTabela();
}

const corpoTabela = document.getElementById("corpoTabela");
const campoBusca = document.getElementById("busca");

// ---------- Resumo ----------
const indTotalAnimais = document.getElementById("indTotalAnimais");
const indMachos = document.getElementById("indMachos");
const indFemeas = document.getElementById("indFemeas");
const indNovosMes = document.getElementById("indNovosMes");
const erroResumo = document.getElementById("erroResumo");

function mostrarErroResumo(mensagem) {
  erroResumo.textContent = mensagem;
  erroResumo.hidden = false;
}

function atualizarResumo() {
  if (animais.length === 0 && erroResumo.hidden === false) return; // mantém o erro visível se já falhou

  const agora = new Date();
  const mesAtual = agora.getMonth();
  const anoAtual = agora.getFullYear();

  let machos = 0, femeas = 0, novosNoMes = 0;

  animais.forEach(a => {
    if (a.sexo === "Macho" || a.sexo === "Macho (Castrado)") machos++;
    else if (a.sexo === "Fêmea") femeas++;

    if (a.nascimento) {
      const [ano, mes] = a.nascimento.split("-").map(Number);
      if (ano === anoAtual && (mes - 1) === mesAtual) novosNoMes++;
    }
  });

  indTotalAnimais.textContent = animais.length;
  indMachos.textContent = machos;
  indFemeas.textContent = femeas;
  indNovosMes.textContent = novosNoMes;
}

function formatarData(iso) {
  if (!iso || typeof iso !== "string") return "-";
  const [ano, mes, dia] = iso.split("-");
  return `${dia}/${mes}/${ano}`;
}

function formatarPeso(peso) {
  if (peso === null || peso === undefined || peso === "") return "-";
  return FW_CONFIG.peso(peso);              // kg, arroba ou libra, conforme Configurações
}

function normalizar(texto) {
  return texto.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

// ---------- Tabela ----------
// "Informações" agora é a própria tabela: dê dois cliques num animal pra ver os detalhes dele
// (antes era: selecionar a linha com um clique e depois apertar um botão "Informações").
function desenharTabela() {
  const termo = normalizar(campoBusca.value.trim());
  const lista = animais.filter(a =>
    !termo || normalizar(`${a.nome} ${a.brinco} ${a.raca} ${a.lote} ${a.status}`).includes(termo)
  );

  corpoTabela.innerHTML = "";

  if (lista.length === 0) {
    const tr = document.createElement("tr");
    tr.innerHTML = '<td class="vazio" colspan="9">Nenhum animal encontrado.</td>';
    corpoTabela.appendChild(tr);
    return;
  }

  lista.forEach(a => {
    const tr = document.createElement("tr");
    tr.dataset.id = a.id;
    tr.title = "Dois cliques para ver as informações";

    [a.id, a.brinco, a.nome, a.tipo, a.sexo, formatarPeso(a.peso), formatarData(a.nascimento), a.status, a.parceria ? `${a.lote} (parceria)` : a.lote]
      .forEach(valor => {
        const td = document.createElement("td");
        td.textContent = valor;
        tr.appendChild(td);
      });

    tr.addEventListener("dblclick", () => {
      window.location.href = `animal.html?id=${a.id}`;
    });
    corpoTabela.appendChild(tr);
  });
}

// ---------- Pesquisar ----------
document.getElementById("btnPesquisar").addEventListener("click", desenharTabela);
campoBusca.addEventListener("keydown", e => {
  if (e.key === "Enter") desenharTabela();
});

carregarAnimais();