(function () {
  const $ = id => document.getElementById(id);
  const mostrar = (el, texto) => { el.textContent = texto; el.hidden = false; };
  const lerJson = r => r.json().catch(() => ({}));
  const hojeISO = () => {
    const d = new Date(), p = n => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  };
  const normalizar = texto => texto.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");

  let animais = [];
  let selecionadoId = null;

  const corpoTabela = $("corpoTabela");
  const campoBusca = $("busca");
  const selecionadoTexto = $("selecionadoTexto");
  const passoEscolha = $("passoEscolha");
  const formBaixa = $("formBaixa");

  async function carregarAnimais() {
    try {
      const r = await fetch("/consultarAnimais");
      if (!r.ok) throw new Error(`Erro ${r.status}`);
      const dados = await r.json();
      animais = dados.animais.map(a => ({
        id: a.id, brinco: a.brinco, nome: a.nome, status: a.status, lote: a.lote ?? a.lote_id
      }));
    } catch (e) {
      console.error("Falha ao carregar animais:", e);
    }
    desenharTabela();
  }

  function desenharTabela() {
    const termo = normalizar(campoBusca.value.trim());
    const lista = animais.filter(a => !termo || normalizar(`${a.nome} ${a.brinco} ${a.lote} ${a.status}`).includes(termo));

    corpoTabela.innerHTML = "";
    if (lista.length === 0) {
      const tr = document.createElement("tr");
      tr.innerHTML = '<td class="vazio" colspan="4">Nenhum animal encontrado.</td>';
      corpoTabela.appendChild(tr);
      return;
    }

    lista.forEach(a => {
      const tr = document.createElement("tr");
      tr.dataset.id = a.id;
      tr.title = "Dois cliques para continuar";
      [a.brinco, a.nome, a.status, a.lote].forEach(valor => {
        const td = document.createElement("td");
        td.textContent = valor;
        tr.appendChild(td);
      });
      tr.addEventListener("dblclick", () => {
        selecionadoId = a.id;
        selecionadoTexto.textContent = `Selecionado: ${a.nome} (brinco ${a.brinco})`;
        irParaPasso2();
      });
      corpoTabela.appendChild(tr);
    });
  }

  function irParaPasso2() {
    passoEscolha.hidden = true;
    formBaixa.hidden = false;
  }
  function voltarParaPasso1() {
    formBaixa.hidden = true;
    passoEscolha.hidden = false;
  }

  $("btnPesquisar").addEventListener("click", desenharTabela);
  campoBusca.addEventListener("keydown", e => { if (e.key === "Enter") desenharTabela(); });
  campoBusca.addEventListener("input", desenharTabela);
  $("btnTrocarAnimal").addEventListener("click", voltarParaPasso1);

  $("dataBaixa").value = hojeISO();
  $("dataBaixa").max = hojeISO();

  $("formBaixa").addEventListener("submit", async e => {
    e.preventDefault();
    const erro = $("erroBaixa");
    erro.hidden = true;

    if (!selecionadoId) return mostrar(erro, "Escolha um animal na lista acima.");
    const motivo = document.querySelector('input[name="motivoBaixa"]:checked');
    const data = $("dataBaixa").value;
    if (!motivo) return mostrar(erro, "Escolha o motivo da baixa: venda, abate ou morte.");
    if (!data) return mostrar(erro, "Informe a data da baixa.");

    const botao = $("confirmarBaixa");
    botao.disabled = true;
    try {
      const resposta = await fetch(`/baixaAnimal/${selecionadoId}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ motivo: motivo.value, data, observacoes: $("obsBaixa").value.trim() })
      });
      if (!resposta.ok) throw new Error((await lerJson(resposta)).detail || "Erro ao registrar a baixa.");
      location.href = "../acoes/baixa-animal.html";
    } catch (erro2) {
      mostrar(erro, erro2.message);
    } finally {
      botao.disabled = false;
    }
  });

  $("btnCancelarBaixa").addEventListener("click", () => { location.href = "../animais/baixa-animal.html"; });

  carregarAnimais();
})();