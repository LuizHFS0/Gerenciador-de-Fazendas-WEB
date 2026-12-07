(function () {
  const $ = id => document.getElementById(id);
  const SEXOS = ["Macho", "Fêmea", "Macho (Castrado)"];

  const mostrar = (el, texto) => { el.textContent = texto; el.hidden = false; };
  const lerJson = r => r.json().catch(() => ({}));
  const senha = campo => (campo.value ? { senha: campo.value } : null);
  const hoje = () => {
    const d = new Date(), p = n => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  };

  const form = $("formCadastro");
  const titulo = $("tituloCadastro");
  const erroCadastro = $("erroCadastro");
  const blocoIndividual = $("blocoIndividual");
  const blocoParceria = $("blocoParceria");
  const campoLote = $("lote");

  function mostrarErroCadastro(mensagem) { mostrar(erroCadastro, mensagem); }

  // ---------- Controle de alterações não salvas ----------
  let formSujo = false;
  let destinoAposSucesso = "animais.html";

  form.addEventListener("input", () => { formSujo = true; });
  form.addEventListener("change", () => { formSujo = true; });

  // Aviso nativo do navegador ao fechar aba/recarregar/digitar outra URL.
  // O texto exibido é controlado pelo navegador, não dá pra customizar.
  window.addEventListener("beforeunload", e => {
    if (!formSujo) return;
    e.preventDefault();
    e.returnValue = "";
  });

  function sairSemConfirmar(destino) {
    formSujo = false; // já vamos sair de propósito, não precisa mais avisar
    location.href = destino;
  }

  $("btnCancelarCadastro").addEventListener("click", () => {
    if (!formSujo) {
      sairSemConfirmar("animais.html");
      return;
    }
    $("modalSairSemSalvar").showModal();
  });

  $("confirmarSairSemSalvar").addEventListener("click", () => {
    $("modalSairSemSalvar").close();
    sairSemConfirmar("animais.html");
  });

  $("cancelarSairSemSalvar").addEventListener("click", () => {
    $("modalSairSemSalvar").close();
  });

  // ---------- Modo do cadastro ----------
  function aplicarModo() {
    const tipo = $("tipoCadastro").value;
    const lote = tipo !== "individual";
    const parceria = tipo === "parceria";
    blocoIndividual.hidden = lote;
    blocoParceria.hidden = !lote;
    $("campoParceiro").hidden = !parceria;
    $("campoPrevisto").hidden = !parceria;
    erroCadastro.hidden = true;
    titulo.textContent = !lote ? "Cadastrar animal" : parceria ? "Cadastrar lote em parceria" : "Cadastrar lote comum";
    if (parceria) $("pDataPrevista").min = hoje();
    if (lote && $("gruposParceria").children.length === 0) adicionarGrupo();
    if (!lote) carregarLotes();
    if (parceria) carregarParceiros();
  }

  function adicionarGrupo() {
    const linha = document.createElement("div");
    linha.className = "linha-grupo";
    linha.innerHTML = `
      <input type="number" class="g-qtd" min="1" step="1" placeholder="Qtd" aria-label="Quantidade">
      <span class="sep">|</span>
      <input type="text" class="g-raca" placeholder="Raça" aria-label="Raça">
      <select class="g-sexo" aria-label="Sexo">${SEXOS.map(s => `<option>${s}</option>`).join("")}</select>
      <button type="button" class="secundario" aria-label="Remover grupo">×</button>`;
    linha.querySelector("button").addEventListener("click", () => {
      if ($("gruposParceria").children.length > 1) { linha.remove(); formSujo = true; }
    });
    $("gruposParceria").appendChild(linha);
    linha.querySelector(".g-qtd").focus();
  }

  $("tipoCadastro").addEventListener("change", aplicarModo);
  $("btnMaisGrupo").addEventListener("click", () => { adicionarGrupo(); formSujo = true; });

  // A lista vem da API toda vez: o que foi criado, renomeado ou desativado em
  // Fazenda → Gestão de lotes já aparece aqui, sem depender de nada fixo na página.
  async function carregarLotes() {
    campoLote.innerHTML = "";
    try {
      const resposta = await fetch("/consultarLotes");
      if (!resposta.ok) throw new Error(`Erro ${resposta.status}`);
      const { lotes } = await resposta.json();
      lotes.forEach(l => campoLote.add(new Option(l.nome, l.nome)));
      if (lotes.length === 0) {
        mostrarErroCadastro("Nenhum lote cadastrado. Crie um em Fazenda → Gestão de lotes.");
      }
    } catch (erro) {
      console.error("Falha ao carregar lotes:", erro);
      mostrarErroCadastro("Não foi possível carregar a lista de lotes.");
    }
  }

  async function carregarParceiros() {
    try {
      const r = await fetch("/parceiros");
      if (!r.ok) return;
      const { parceiros } = await r.json();
      $("listaParceiros").replaceChildren(...parceiros.map(p => new Option(p.nome)));
    } catch (e) { console.error("Falha ao carregar parceiros:", e); }
  }

  // ---------- Cadastro: animal individual ----------
  async function enviarIndividual() {
    const nome = $("nome").value.trim();
    const brinco = $("brinco").value.trim();
    const pesoTexto = $("peso").value;

    if (!nome || !brinco) return mostrarErroCadastro("Preencha o nome e o brinco.");
    if (!campoLote.value) {
      return mostrarErroCadastro("Escolha um lote. Se não houver nenhum, crie em Fazenda → Gestão de lotes.");
    }

    const novoAnimal = {
      brinco, nome,
      tipo: $("tipo").value, sexo: $("sexo").value,
      peso_atual: pesoTexto === "" ? null : Number(pesoTexto),
      raca: $("raca").value.trim(), origem: $("origem").value.trim(),
      data_nascimento: $("nascimento").value || null,
      status: $("status").value, lote: campoLote.value,
      observacoes: $("observacoes").value.trim()
    };

    const resposta = await fetch("/cadastrarAnimal", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(novoAnimal)
    });
    if (!resposta.ok) {
      const erro = await lerJson(resposta);
      throw new Error(erro.detail || "Erro ao cadastrar o animal.");
    }

    formSujo = false;
    destinoAposSucesso = "animais.html";
    $("textoSucesso").textContent = `O animal "${nome}" foi cadastrado com sucesso!`;
    $("modalSucesso").showModal();
  }

  // ---------- Cadastro: lote em parceria ou comum ----------
  async function enviarLote() {
    const dados = {
      lote: {
        nome: $("pLoteNome").value.trim(), tamanho: $("pTamanho").value,
        localizacao: $("pLocalizacao").value.trim(), descricao: $("pDescricao").value.trim()
      },
      tipo: $("tipoCadastro").value === "comum" ? "comum" : "parceria",
      parceiro: $("pParceiro").value.trim(),
      data_prevista_saida: $("pDataPrevista").value,
      observacoes: $("pObs").value.trim(),
      grupos: [...document.querySelectorAll("#gruposParceria .linha-grupo")].map(l => ({
        quantidade: l.querySelector(".g-qtd").value,
        raca: l.querySelector(".g-raca").value.trim(),
        sexo: l.querySelector(".g-sexo").value
      })),
      autorizacao: senha($("pSenha"))
    };

    if (!dados.lote.nome) return mostrarErroCadastro("Informe o nome do lote.");
    if (dados.tipo === "parceria" && !dados.parceiro) return mostrarErroCadastro("Informe o nome do fazendeiro parceiro.");
    if (dados.grupos.some(g => !(Number(g.quantidade) >= 1) || !g.raca)) {
      return mostrarErroCadastro("Preencha a quantidade e a raça de todos os grupos.");
    }
    if (dados.tipo === "parceria" && !dados.data_prevista_saida) return mostrarErroCadastro("Informe a data prevista de saída.");

    const r = await fetch("/cadastrarLoteParceria", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(dados)
    });
    const corpo = await lerJson(r);
    if (r.status === 403) {
      $("blocoAutorizacao").hidden = false;
      $("pSenha").focus();
      throw new Error(corpo.detail || "Peça a senha de confirmação do gerente.");
    }
    if (!r.ok) throw new Error(corpo.detail || "Erro ao cadastrar o lote em parceria.");

    formSujo = false;

    if ($("pPesoIndividual").checked) return abrirPesos(corpo.lote_id, corpo.animais);

    destinoAposSucesso = "animais.html";
    $("textoSucesso").textContent = `O lote "${dados.lote.nome}" foi cadastrado com sucesso!`;
    $("modalSucesso").showModal();
  }

  $("okSucesso").addEventListener("click", () => {
    $("modalSucesso").close();
    location.href = destinoAposSucesso;
  });

  form.addEventListener("submit", async e => {
    e.preventDefault();
    erroCadastro.hidden = true;
    const botao = form.querySelector('button[type="submit"]');
    botao.disabled = true;
    try {
      if ($("tipoCadastro").value === "individual") await enviarIndividual();
      else await enviarLote();
    } catch (erro) {
      mostrarErroCadastro(erro.message);
    } finally {
      botao.disabled = false;
    }
  });

  // ---------- Peso de entrada (lote) ----------
  let loteDosPesos = null;

  function abrirPesos(loteId, lista) {
    loteDosPesos = loteId;
    $("erroPesos").hidden = true;
    $("corpoPesos").replaceChildren(...lista.map(a => {
      const tr = document.createElement("tr");
      tr.dataset.id = a.id;
      [a.nome, a.brinco].forEach(v => { const td = document.createElement("td"); td.textContent = v; tr.appendChild(td); });
      const td = document.createElement("td");
      const input = document.createElement("input");
      input.type = "number"; input.min = "0"; input.step = "0.1";
      input.setAttribute("aria-label", `Peso de ${a.nome}`);
      td.appendChild(input); tr.appendChild(td);
      return tr;
    }));
    $("modalPesosParceria").showModal();
  }

  $("pularPesos").addEventListener("click", () => { $("modalPesosParceria").close(); location.href = "animais.html"; });
  $("salvarPesos").addEventListener("click", async () => {
    const pesos = [...document.querySelectorAll("#corpoPesos tr")]
      .map(tr => ({ animal_id: Number(tr.dataset.id), peso: tr.querySelector("input").value }))
      .filter(p => p.peso !== "")
      .map(p => ({ ...p, peso: Number(p.peso) }));
    if (pesos.length === 0) { $("modalPesosParceria").close(); location.href = "animais.html"; return; }
    if (pesos.some(p => !(p.peso > 0))) return mostrar($("erroPesos"), "Os pesos devem ser maiores que zero.");
    try {
      const r = await fetch(`/pesosEntradaLote/${loteDosPesos}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pesos })
      });
      if (!r.ok) throw new Error((await lerJson(r)).detail || "Erro ao salvar os pesos.");
      $("modalPesosParceria").close();
      location.href = "animais.html";
    } catch (e) {
      mostrar($("erroPesos"), e.message);
    }
  });

  aplicarModo();
})();