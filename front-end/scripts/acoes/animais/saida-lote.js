// Saída de lote em parceria — tela própria (antes era um modal dentro de animais.html).
// Consome os mesmos endpoints que já existiam: /consultarAnimais, /lotesParceria e /saidaLoteParceria/{id}.
(function () {
  const $ = id => document.getElementById(id);
  const MOTIVOS = ["Abate", "Venda", "Devolução ao parceiro", "Morte"];

  const formatarData = iso => {
    if (!iso || typeof iso !== "string") return "-";
    const [ano, mes, dia] = iso.slice(0, 10).split("-");
    return `${dia}/${mes}/${ano}`;
  };
  const hoje = () => {
    const d = new Date(), p = n => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  };
  const mostrar = (el, texto) => { el.textContent = texto; el.hidden = false; };
  const lerJson = r => r.json().catch(() => ({}));
  const senha = campo => (campo.value ? { senha: campo.value } : null);

  let animais = [];      // lista completa de animais, só para montar "escolher manualmente"
  let lotesSaida = [];
  let pendente = null;          // saída esperando os pesos: { loteId, corpo, lista }
  let pesosDigitados = {};      // id -> texto digitado (não se perde se for preciso tentar de novo)

  async function carregarAnimais() {
    try {
      const r = await fetch("/consultarAnimais");
      if (!r.ok) throw new Error(`Erro ${r.status}`);
      const dados = await r.json();
      animais = dados.animais.map(a => ({
        id: a.id, nome: a.nome, brinco: a.brinco, raca: a.raca, sexo: a.sexo,
        lote: a.lote ?? a.lote_id, peso: a.peso_atual ?? a.peso
      }));
    } catch (e) {
      console.error("Falha ao carregar animais:", e);
    }
  }

  function desenharGruposSaida() {
    const lote = lotesSaida.find(l => String(l.id) === $("sLote").value);
    $("sResumo").textContent = lote
      ? `Parceiro: ${lote.parceiro || "-"} · saída prevista: ${formatarData(lote.data_prevista_saida)} · ${lote.animais} animais no lote`
      : "";
    $("sGrupos").replaceChildren();
    if (!lote) return;

    lote.grupos.forEach(g => {
      const bloco = document.createElement("div");
      bloco.className = "grupo-saida";
      bloco.dataset.raca = g.raca;
      bloco.dataset.sexo = g.sexo;

      const topo = document.createElement("div");
      topo.className = "topo-grupo";
      const rotulo = document.createElement("span");
      rotulo.textContent = `${g.raca || "Sem raça"} · ${g.sexo} (disponíveis: ${g.quantidade})`;
      const qtd = document.createElement("input");
      qtd.type = "number"; qtd.className = "s-qtd"; qtd.min = "0"; qtd.max = String(g.quantidade); qtd.value = "0";
      qtd.setAttribute("aria-label", `Quantidade de ${g.raca} ${g.sexo}`);
      topo.append(rotulo, qtd);

      const det = document.createElement("details");
      const resumo = document.createElement("summary");
      resumo.textContent = "Escolher animais manualmente";
      const lista = document.createElement("div");
      lista.className = "animais-grupo";
      animais.filter(a => a.lote === lote.nome && a.raca === g.raca && a.sexo === g.sexo).forEach(a => {
        const rot = document.createElement("label");
        const cx = document.createElement("input");
        cx.type = "checkbox"; cx.value = a.id;
        cx.addEventListener("change", () => {
          const marcados = lista.querySelectorAll("input:checked").length;
          qtd.disabled = marcados > 0;
          if (marcados > 0) qtd.value = String(marcados);
        });
        rot.append(cx, ` ${a.nome}`);
        lista.appendChild(rot);
      });
      det.append(resumo, lista);
      bloco.append(topo, det);
      $("sGrupos").appendChild(bloco);
    });
  }

  // mesma regra do servidor: primeiro os escolhidos a dedo, depois os mais antigos (menor id) de cada grupo
  function animaisDaSaida(lote, grupos, idsManuais) {
    const doLote = animais.filter(a => a.lote === lote.nome).sort((x, y) => x.id - y.id);
    const escolhidos = [...idsManuais];
    grupos.forEach(g => {
      const resto = doLote.filter(a => a.raca === g.raca && a.sexo === g.sexo && !escolhidos.includes(a.id));
      escolhidos.push(...resto.slice(0, g.quantidade).map(a => a.id));
    });
    return escolhidos.map(id => doLote.find(a => a.id === id)).filter(Boolean);
  }

  async function enviarSaida(loteId, corpo) {
    try {
      const r = await fetch(`/saidaLoteParceria/${loteId}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo)
      });
      const resp = await lerJson(r);
      if (r.status === 403) {
        $("modalPesosSaida").close();
        $("sAutorizacao").hidden = false;
        $("sSenha").focus();
        throw new Error(resp.detail || "Peça a senha de confirmação do gerente.");
      }
      if (!r.ok) throw new Error(resp.detail || "Erro ao registrar a saída.");
      $("modalPesosSaida").close();
      if (resp.lote_vazio) {
        $("modalLoteVazio").showModal();
      } else {
        location.href = "../animais.html";
      }
    } catch (err) {
      mostrar($("modalPesosSaida").open ? $("erroPesosSaida") : $("erroSaida"), err.message);
    }
  }

  function abrirPesosSaida() {
    $("erroPesosSaida").hidden = true;
    $("corpoPesosSaida").replaceChildren(...pendente.lista.map(a => {
      const tr = document.createElement("tr");
      tr.dataset.id = a.id;
      [a.nome, a.brinco].forEach(v => { const td = document.createElement("td"); td.textContent = v; tr.appendChild(td); });
      const td = document.createElement("td");
      const input = document.createElement("input");
      input.type = "number"; input.min = "0"; input.step = "0.1";
      input.value = pesosDigitados[a.id] ?? "";
      input.placeholder = a.peso ?? "";
      input.setAttribute("aria-label", `Peso de saída de ${a.nome}`);
      td.appendChild(input); tr.appendChild(td);
      return tr;
    }));
    $("modalPesosSaida").showModal();
  }

  async function iniciar() {
    $("sMotivo").replaceChildren(...MOTIVOS.map(m => new Option(m)));
    $("sData").value = hoje();
    $("sData").max = hoje();

    await carregarAnimais();
    try {
      const r = await fetch("/lotesParceria");
      if (!r.ok) throw new Error(`Erro ${r.status}`);
      lotesSaida = (await r.json()).lotes.filter(l => l.animais > 0);
    } catch (e) {
      lotesSaida = [];
      mostrar($("erroSaida"), "Não foi possível carregar os lotes em parceria.");
    }
    $("sLote").replaceChildren(...lotesSaida.map(l => new Option(`${l.nome} — ${l.parceiro || "sem parceiro"}`, l.id)));
    if (lotesSaida.length === 0) {
      $("semLotes").hidden = false;
      $("formSaidaLote").hidden = true;
      return;
    }
    desenharGruposSaida();
  }

  $("sLote").addEventListener("change", desenharGruposSaida);

  $("formSaidaLote").addEventListener("submit", async e => {
    e.preventDefault();
    const erro = $("erroSaida");
    erro.hidden = true;
    const loteId = $("sLote").value;
    if (!loteId) return mostrar(erro, "Escolha um lote.");
    if (!$("sData").value) return mostrar(erro, "Informe a data da saída.");

    const grupos = [], animalIds = [];
    document.querySelectorAll("#sGrupos .grupo-saida").forEach(bloco => {
      const marcados = [...bloco.querySelectorAll("input[type=checkbox]:checked")].map(c => Number(c.value));
      if (marcados.length > 0) return animalIds.push(...marcados);
      const n = Number(bloco.querySelector(".s-qtd").value);
      if (n > 0) grupos.push({ raca: bloco.dataset.raca, sexo: bloco.dataset.sexo, quantidade: n });
    });
    if (grupos.length === 0 && animalIds.length === 0) {
      return mostrar(erro, "Informe quantos animais saem (ou escolha-os manualmente).");
    }

    const base = {
      motivo: $("sMotivo").value, data: $("sData").value, destino: $("sDestino").value.trim(),
      observacoes: $("sObs").value.trim(), autorizacao: senha($("sSenha"))
    };

    if ($("sPesoIndividual").checked) {
      const lote = lotesSaida.find(l => String(l.id) === loteId);
      const esperado = animalIds.length + grupos.reduce((soma, g) => soma + g.quantidade, 0);
      const lista = animaisDaSaida(lote, grupos, animalIds);
      if (lista.length !== esperado) {
        return mostrar(erro, "A lista de animais mudou. Recarregue a página e tente outra vez.");
      }
      pendente = { loteId, corpo: { ...base, grupos: [], animal_ids: lista.map(a => a.id) }, lista };
      return abrirPesosSaida();
    }

    const botao = $("confirmarSaida");
    botao.disabled = true;
    await enviarSaida(loteId, { ...base, grupos, animal_ids: animalIds });
    botao.disabled = false;
  });

  $("voltarPesosSaida").addEventListener("click", () => $("modalPesosSaida").close());
  $("confirmarPesosSaida").addEventListener("click", async () => {
    if (!pendente) return;
    const pesos = {};
    for (const tr of document.querySelectorAll("#corpoPesosSaida tr")) {
      const texto = tr.querySelector("input").value;
      pesosDigitados[tr.dataset.id] = texto;
      if (texto === "") continue;
      if (!(Number(texto) > 0)) return mostrar($("erroPesosSaida"), "Os pesos devem ser maiores que zero.");
      pesos[tr.dataset.id] = Number(texto);
    }
    const botao = $("confirmarPesosSaida");
    botao.disabled = true;
    await enviarSaida(pendente.loteId, { ...pendente.corpo, pesos });
    botao.disabled = false;
  });

  document.querySelectorAll("#modalLoteVazio [data-fechar]").forEach(b =>
    b.addEventListener("click", () => { $(b.dataset.fechar).close(); location.href = "../animais.html"; }));

  $("btnCancelarSaida").addEventListener("click", () => { location.href = "../animais.html"; });

  document.addEventListener("DOMContentLoaded", iniciar);
})();