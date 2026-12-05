const API = "";
const maquinas = [];
let maquinaSelecionada = null;

const $ = id => document.getElementById(id);

function normalizar(texto) {
  return String(texto ?? "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

// ---------- Carregar máquinas (passo 1) ----------
async function carregarMaquinas() {
  try {
    const resposta = await fetch(`${API}/consultarMaquinas`);
    if (!resposta.ok) throw new Error(`Erro ${resposta.status}`);
    const dados = await resposta.json();
    maquinas.length = 0;
    maquinas.push(...dados.maquinas);
  } catch (erro) {
    console.error("Falha ao carregar máquinas:", erro);
  }
  desenharTabela();
}

function desenharTabela() {
  const termo = normalizar($("busca").value.trim());
  const lista = maquinas.filter(m => !termo || normalizar(`${m.nome} ${m.tipo} ${m.status}`).includes(termo));

  $("corpoTabela").innerHTML = "";

  if (lista.length === 0) {
    $("corpoTabela").innerHTML = '<tr><td class="vazio" colspan="4">Nenhuma máquina encontrada.</td></tr>';
    return;
  }

  lista.forEach(m => {
    const tr = document.createElement("tr");
    tr.title = "Dois cliques para selecionar";
    [m.id, m.nome, m.tipo, m.status].forEach(valor => {
      const td = document.createElement("td");
      td.textContent = valor ?? "-";
      tr.appendChild(td);
    });
    tr.addEventListener("dblclick", () => selecionarMaquina(m));
    $("corpoTabela").appendChild(tr);
  });
}

$("btnPesquisar").addEventListener("click", desenharTabela);
$("busca").addEventListener("keydown", e => {
  if (e.key === "Enter") desenharTabela();
});

// ---------- Selecionar máquina (passo 1 -> passo 2) ----------
function selecionarMaquina(maquina) {
  maquinaSelecionada = maquina;
  $("passoEscolha").hidden = true;
  $("formBaixa").hidden = false;
  $("selecionadoTexto").textContent = `${maquina.nome} — ${maquina.tipo || "sem tipo"} (status atual: ${maquina.status})`;
  $("formBaixa").reset();
  $("dataBaixa").value = new Date().toISOString().slice(0, 10);
  $("erroBaixa").hidden = true;
}

$("btnTrocarMaquina").addEventListener("click", () => {
  maquinaSelecionada = null;
  $("formBaixa").hidden = true;
  $("passoEscolha").hidden = false;
});

$("btnCancelarBaixa").addEventListener("click", () => {
  window.location.href = `maquina.html?id=${maquinaSelecionada ? maquinaSelecionada.id : ""}`;
});

// ---------- Verificar se veio com ?id= já selecionado ----------
async function verificarIdNaUrl() {
  const id = new URLSearchParams(location.search).get("id");
  if (!id) return;
  await carregarMaquinas();
  const maquina = maquinas.find(m => m.id === Number(id));
  if (maquina) selecionarMaquina(maquina);
}

// ---------- Enviar baixa ----------
$("formBaixa").addEventListener("submit", async e => {
  e.preventDefault();

  const motivo = document.querySelector('input[name="motivoBaixa"]:checked');
  if (!motivo) {
    mostrarErroBaixa("Escolha o motivo da baixa.");
    return;
  }
  if (!$("dataBaixa").value) {
    mostrarErroBaixa("Informe a data da baixa.");
    return;
  }

  try {
    const resposta = await fetch(`${API}/baixaMaquina/${maquinaSelecionada.id}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        motivo: motivo.value,
        data: $("dataBaixa").value,
        observacoes: $("obsBaixa").value.trim()
      })
    });

    if (!resposta.ok) {
      const erro = await resposta.json().catch(() => ({}));
      throw new Error(erro.detail || "Erro ao registrar a baixa.");
    }

    window.location.href = "maquinas.html";
  } catch (erro) {
    mostrarErroBaixa(erro.message);
  }
});

function mostrarErroBaixa(mensagem) {
  $("erroBaixa").textContent = mensagem;
  $("erroBaixa").hidden = false;
}

// ---------- Início ----------
carregarMaquinas();
verificarIdNaUrl();