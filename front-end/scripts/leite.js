// ---------- utilidades locais ----------
function diasDoMesAteHoje() {
  return new Date().getDate();   // ex.: dia 15 -> janela dos últimos 15 dias = dia 1 até hoje
}

function celula(tr, texto) {
  const td = document.createElement("td");
  td.textContent = texto;
  tr.appendChild(td);
}

function linha(valores, classes = []) {
  const tr = document.createElement("tr");
  valores.forEach((valor, i) => {
    const td = document.createElement("td");
    td.textContent = valor;
    if (classes[i]) td.className = classes[i];
    tr.appendChild(td);
  });
  return tr;
}

// ============================================================
// Resumo do mês
// ============================================================
const erroResumo = $("erroResumo");

function desenharTop(lista) {
  const corpo = $("corpoTop");
  corpo.innerHTML = "";

  if (lista.length === 0) {
    corpo.innerHTML = '<tr><td class="vazio" colspan="6">Nenhuma produção registrada neste mês.</td></tr>';
    return;
  }

  const maior = lista[0].total;
  lista.forEach((vaca, i) => {
    const tr = document.createElement("tr");
    celula(tr, i + 1);
    celula(tr, vaca.nome);
    celula(tr, vaca.brinco || "-");
    celula(tr, vaca.lote || "-");
    celula(tr, formatarLitros(vaca.total));

    const td = document.createElement("td");
    const barra = document.createElement("div");
    barra.className = "rank-barra";
    const preenchido = document.createElement("span");
    preenchido.style.width = `${maior > 0 ? (vaca.total / maior) * 100 : 0}%`;
    barra.appendChild(preenchido);
    td.appendChild(barra);
    tr.appendChild(td);

    corpo.appendChild(tr);
  });
}

async function carregarResumo() {
  erroResumo.hidden = true;
  try {
    const d = await api(`/dashboardLeite?dias=${diasDoMesAteHoje()}`);
    $("indLitrosMes").textContent = formatarLitros(d.litros_periodo);
    $("indMedia").textContent = formatarLitros(d.media_diaria);
    $("indVacas").textContent = d.vacas_produzindo;
    desenharTop(d.top5);
  } catch (erro) {
    mostrarMensagem(erroResumo, erro.message);
  }
}

// ============================================================
// Lançar leite de hoje
// ============================================================
let contexto = null;      // { data, responsavel, lote } depois de confirmado
let entradas = [];        // [{ id, nome, manha: <input>, tarde: <input> }]

const formInicio = $("formInicio");
const erroInicio = $("erroInicio");
const modalConfirma = $("modalConfirma");
const formMedicao = $("formMedicao");
const erroMedicao = $("erroMedicao");

function travarInicio(travar) {
  ["data", "responsavel", "lote", "btnConfirmaLote"].forEach(id => { $(id).disabled = travar; });
  $("avisoTravado").hidden = !travar;
}

formInicio.addEventListener("submit", e => {
  e.preventDefault();
  erroInicio.hidden = true;

  const data = $("data").value;
  const responsavel = $("responsavel").value.trim();
  const lote = $("lote").value;

  if (!data || !responsavel || !lote) {
    mostrarMensagem(erroInicio, "Preencha a data, o responsável e o lote.");
    return;
  }
  if (data > hojeISO()) {
    mostrarMensagem(erroInicio, "A data não pode ser futura.");
    return;
  }

  contexto = { data, responsavel, lote };

  const lista = $("confirmaDados");
  lista.innerHTML = "";
  [["Lote", lote], ["Data", formatarData(data)], ["Responsável", responsavel]].forEach(([rotulo, valor]) => {
    const dt = document.createElement("dt");
    const dd = document.createElement("dd");
    dt.textContent = rotulo;
    dd.textContent = valor;
    lista.append(dt, dd);
  });
  modalConfirma.showModal();
});

$("okConfirma").addEventListener("click", async () => {
  modalConfirma.close();
  travarInicio(true);
  try {
    const dados = await api(`/vacasDoLote/${encodeURIComponent(contexto.lote)}?data=${contexto.data}`);
    desenharVacas(dados.vacas, dados.ignoradas || [], dados.total_animais || 0);
  } catch (erro) {
    travarInicio(false);          // não deu para carregar: libera para tentar de novo
    contexto = null;
    mostrarMensagem(erroInicio, erro.message);
  }
});

function criarEntrada(vaca, turno, valor) {
  const input = document.createElement("input");
  input.type = "number";
  input.min = "0";
  input.step = "0.1";
  input.inputMode = "decimal";
  input.className = "entrada-litros";
  input.setAttribute("aria-label", `Leite da ${turno} de ${vaca.nome}`);
  if (valor !== null && valor !== undefined) input.value = valor;
  input.addEventListener("input", atualizarTotal);
  return input;
}

function desenharVacas(vacas, ignoradas, totalAnimais) {
  const corpo = $("corpoVacas");
  corpo.innerHTML = "";
  entradas = [];
  $("tituloMedicao").textContent = `Leite por vaca: lote ${contexto.lote}, ${formatarData(contexto.data)}`;

  if (vacas.length === 0) {
    const motivo = totalAnimais === 0
      ? "Este lote não tem animais cadastrados."
      : "Este lote não tem vacas em produção.";
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.className = "vazio";
    td.colSpan = 3;
    td.textContent = `${motivo} Cancele e escolha outro lote.`;
    tr.appendChild(td);
    corpo.appendChild(tr);
    $("btnSalvar").hidden = true;
  } else {
    $("btnSalvar").hidden = false;
    vacas.forEach(vaca => {
      const tr = document.createElement("tr");

      const tdNome = document.createElement("td");
      tdNome.className = "esq";
      tdNome.textContent = vaca.nome;
      const brinco = document.createElement("span");
      brinco.className = "brinco";
      brinco.textContent = `Brinco ${vaca.brinco || "-"}`;
      tdNome.appendChild(brinco);
      tr.appendChild(tdNome);

      const manha = criarEntrada(vaca, "manhã", vaca.manha);
      const tarde = criarEntrada(vaca, "tarde", vaca.tarde);
      [manha, tarde].forEach(input => {
        const td = document.createElement("td");
        td.appendChild(input);
        tr.appendChild(td);
      });

      entradas.push({ id: vaca.id, nome: vaca.nome, manha, tarde });
      corpo.appendChild(tr);
    });
  }

  const fora = $("foraDaLista");
  if (ignoradas.length) {
    fora.textContent = "Só entram fêmeas do tipo Leite que não estão secas. Fora da lista: " +
      ignoradas.map(i => `${i.nome} (${i.motivo})`).join(", ") + ".";
    fora.hidden = false;
  } else {
    fora.hidden = true;
  }

  $("secaoMedicao").hidden = false;
  atualizarTotal();
  const primeiro = corpo.querySelector("input");
  if (primeiro) primeiro.focus();
  $("secaoMedicao").scrollIntoView({ behavior: "smooth", block: "start" });
}

function atualizarTotal() {
  let total = 0;
  entradas.forEach(e => {
    [e.manha, e.tarde].forEach(input => {
      const v = Number(input.value);
      if (input.value !== "" && Number.isFinite(v) && v > 0) total += v;
    });
  });
  $("totalDigitado").textContent = entradas.length ? `Total digitado: ${formatarLitros(total)}` : "";
}

// Enter passa para o próximo campo em vez de enviar a medição sem querer
formMedicao.addEventListener("keydown", e => {
  if (e.key !== "Enter" || e.target.tagName !== "INPUT") return;
  e.preventDefault();
  const campos = [...formMedicao.querySelectorAll("input")];
  const proximo = campos[campos.indexOf(e.target) + 1];
  (proximo || $("btnSalvar")).focus();
});

function cancelarLancamento() {
  contexto = null;
  entradas = [];
  formInicio.reset();
  $("data").value = hojeISO();
  $("secaoMedicao").hidden = true;
  travarInicio(false);
}
$("btnCancelar").addEventListener("click", cancelarLancamento);

formMedicao.addEventListener("submit", async e => {
  e.preventDefault();
  erroMedicao.hidden = true;

  let preenchidos = 0;
  const medicoes = [];
  for (const entrada of entradas) {
    const item = { animal_id: entrada.id, manha: null, tarde: null };
    for (const turno of ["manha", "tarde"]) {
      const texto = entrada[turno].value;
      if (texto === "") continue;
      const valor = Number(texto);
      if (!Number.isFinite(valor) || valor < 0) {
        mostrarMensagem(erroMedicao, `Valor inválido para ${entrada.nome}. Use um número igual ou maior que zero.`);
        entrada[turno].focus();
        return;
      }
      item[turno] = valor;
      preenchidos++;
    }
    medicoes.push(item);
  }

  if (preenchidos === 0) {
    mostrarMensagem(erroMedicao, "Preencha o leite de pelo menos uma vaca.");
    return;
  }

  const botao = $("btnSalvar");
  botao.disabled = true;
  try {
    const resposta = await api("/registrarProducaoLeite", {
      method: "POST",
      body: JSON.stringify({ ...contexto, medicoes })
    });
    $("textoSucesso").textContent =
      `${resposta.registros} lançamento(s) salvos para o lote ${contexto.lote} em ${formatarData(contexto.data)}.`;
    $("modalSucesso").showModal();
  } catch (erro) {
    mostrarMensagem(erroMedicao, erro.message);
  } finally {
    botao.disabled = false;
  }
});

$("okSucesso").addEventListener("click", () => {
  $("modalSucesso").close();
  cancelarLancamento();
  carregarResumo();       // os números do mês e o histórico já mudaram
  carregarHistorico();
});

// ============================================================
// Histórico
// ============================================================
const erroHistorico = $("erroHistorico");

function filtrosHistorico() {
  const data = $("dataHistorica").value;
  const filtros = {
    lote: $("loteHistorico").value,
    ordem: $("ordemHistorico").value
  };
  // com uma data específica escolhida, o período em dias não faz sentido (e o back-end o ignora)
  if (data) filtros.data = data;
  else filtros.dias = $("periodoHistorico").value;
  return new URLSearchParams(filtros);
}

async function carregarDatasHistorico() {
  const select = $("dataHistorica");
  const selecionado = select.value;
  try {
    const dados = await api(`/datasProducaoLeite?lote=${encodeURIComponent($("loteHistorico").value)}`);
    select.innerHTML = "";
    select.add(new Option("Todas as datas", ""));
    dados.datas.forEach(d => select.add(new Option(formatarData(d), d)));
    // mantém a data escolhida se ela ainda existir pra esse lote; senão volta pra "Todas as datas"
    if ([...select.options].some(o => o.value === selecionado)) select.value = selecionado;
  } catch (erro) {
    console.error(erro);
  }
  $("periodoHistorico").disabled = select.value !== "";
}

function desenharHistorico(vacas) {
  const corpo = $("corpoHistorico");
  const rodape = $("rodapeHistorico");
  corpo.innerHTML = "";
  rodape.innerHTML = "";

  if (vacas.length === 0) {
    corpo.innerHTML = '<tr><td class="vazio" colspan="7">Nenhuma vaca encontrada para este filtro.</td></tr>';
    return;
  }

  let manha = 0, tarde = 0;
  vacas.forEach(v => {
    manha += v.manha;
    tarde += v.tarde;
    corpo.appendChild(linha(
      [v.nome, v.brinco || "-", v.lote || "-", v.status || "-",
       formatarLitros(v.manha), formatarLitros(v.tarde), formatarLitros(v.total)],
      ["esq"]));
  });

  rodape.appendChild(linha(
    [`${vacas.length} vaca(s)`, "", "", "", formatarLitros(manha), formatarLitros(tarde), formatarLitros(manha + tarde)],
    ["esq"]));
}

async function carregarHistorico() {
  erroHistorico.hidden = true;
  try {
    const dados = await api(`/consultarProducaoLeite?${filtrosHistorico()}`);
    desenharHistorico(dados.vacas);
  } catch (erro) {
    mostrarMensagem(erroHistorico, erro.message);
  }
}

["periodoHistorico", "ordemHistorico"].forEach(id => $(id).addEventListener("change", carregarHistorico));

$("loteHistorico").addEventListener("change", async () => {
  await carregarDatasHistorico();   // as datas disponíveis mudam de lote pra lote
  carregarHistorico();
});

$("dataHistorica").addEventListener("change", () => {
  $("periodoHistorico").disabled = $("dataHistorica").value !== "";
  carregarHistorico();
});

$("btnPdfHistorico").addEventListener("click", async () => {
  const botao = $("btnPdfHistorico");
  botao.disabled = true;
  erroHistorico.hidden = true;
  try {
    await baixarRelatorio(`/relatorioLeite?${filtrosHistorico()}`);
  } catch (erro) {
    mostrarMensagem(erroHistorico, erro.message);
  } finally {
    botao.disabled = false;
  }
});

// ============================================================
// Carga inicial
// ============================================================
(async () => {
  $("data").value = hojeISO();
  $("data").max = hojeISO();

  try {
    await carregarLotes($("lote"), "Selecione o lote");
    await carregarLotes($("loteHistorico"), "Todos os lotes");
    await carregarDatasHistorico();
  } catch (erro) {
    mostrarMensagem(erroInicio, erro.message);
  }

  // veio de uma vaca individual (animal.html) com o lote dela já escolhido
  const loteParam = new URLSearchParams(location.search).get("lote");
  if (loteParam && [...$("lote").options].some(o => o.value === loteParam)) {
    $("lote").value = loteParam;
  }

  await FW_CONFIG.pronto;                                  // período padrão escolhido em Configurações
  const padrao = String(FW_CONFIG.get().relatorio_periodo_dias);
  if ([...$("periodoHistorico").options].some(o => o.value === padrao)) $("periodoHistorico").value = padrao;

  carregarResumo();
  carregarHistorico();
})();
