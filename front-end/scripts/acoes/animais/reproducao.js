const bezerros = [];

function formatarData(iso) {
  if (!iso) return "-";
  const [ano, mes, dia] = iso.split("-");
  return `${dia}/${mes}/${ano}`;
}

function calcularIdade(iso) {
  if (!iso) return "-";
  const nascimento = new Date(iso + "T00:00:00");
  const hoje = new Date();
  let meses = (hoje.getFullYear() - nascimento.getFullYear()) * 12 + (hoje.getMonth() - nascimento.getMonth());
  if (hoje.getDate() < nascimento.getDate()) meses--;
  if (meses < 1) {
    const dias = Math.floor((hoje - nascimento) / 86400000);
    return `${dias} dia(s)`;
  }
  if (meses < 24) return `${meses} mês(es)`;
  return `${Math.floor(meses / 12)} ano(s)`;
}

function rotuloParto(tipo) {
  return { unico: "Único", gemeos: "Gêmeos" }[tipo] || "-";
}

function normalizar(texto) {
  return (texto || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

const corpoTabela = document.getElementById("corpoTabela");
const campoBusca = document.getElementById("busca");
const filtroSexo = document.getElementById("filtroSexo");
const filtroParto = document.getElementById("filtroParto");

function desenharTabela() {
  const termo = normalizar(campoBusca.value.trim());
  const sexo = filtroSexo.value;
  const parto = filtroParto.value;

  const lista = bezerros.filter(b => {
    if (sexo && b.sexo !== sexo) return false;
    if (parto && b.tipo_parto !== parto) return false;
    if (termo && !normalizar(`${b.nome} ${b.brinco} ${b.mae_nome}`).includes(termo)) return false;
    return true;
  });

  corpoTabela.innerHTML = "";

  if (lista.length === 0) {
    corpoTabela.innerHTML = '<tr><td class="vazio" colspan="9">Nenhum bezerro encontrado.</td></tr>';
    return;
  }

  lista.forEach(b => {
    const tr = document.createElement("tr");
    tr.title = "Dois cliques para ver as informações";
    [
      b.brinco, b.nome, formatarData(b.data_nascimento), calcularIdade(b.data_nascimento),
      b.sexo, rotuloParto(b.tipo_parto),
      b.mae_nome ? `${b.mae_nome}${b.mae_brinco ? " (" + b.mae_brinco + ")" : ""}` : "-",
      b.pai_nome || "-", b.status
    ].forEach(valor => {
      const td = document.createElement("td");
      td.textContent = valor;
      tr.appendChild(td);
    });
    tr.addEventListener("dblclick", () => { window.location.href = '../../animal.html?id=' + b.id; });
    corpoTabela.appendChild(tr);
  });
}

async function carregarBezerros() {
  try {
    await FW_CONFIG.pronto;
    const [respBezerros, respAlertas] = await Promise.all([
      fetch("/bezerros"),
      fetch("/bezerros/alertas"),
    ]);
    if (!respBezerros.ok) throw new Error(`Erro ${respBezerros.status}`);
    const dados = await respBezerros.json();

    bezerros.length = 0;
    bezerros.push(...dados.bezerros);

    document.getElementById("totalBezerros").textContent = dados.resumo.total;
    document.getElementById("machosFemeas").textContent = `${dados.resumo.machos} × ${dados.resumo.femeas}`;
    document.getElementById("nascidosMes").textContent = dados.resumo.nascidos_no_mes;

    if (respAlertas.ok) {
      const alertas = await respAlertas.json();
      document.getElementById("totalAvisos").textContent = alertas.total;
    }
  } catch (erro) {
    console.error("Falha ao carregar bezerros:", erro);
  }
  desenharTabela();
}

document.getElementById("btnPesquisar").addEventListener("click", desenharTabela);
filtroSexo.addEventListener("change", desenharTabela);
filtroParto.addEventListener("change", desenharTabela);
campoBusca.addEventListener("keydown", e => { if (e.key === "Enter") desenharTabela(); });

carregarBezerros();