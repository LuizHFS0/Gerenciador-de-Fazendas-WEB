// Alertas de lote em parceria (saída prevista vencida ou próxima).
// O cadastro de lote em parceria e a saída de lote viraram telas próprias:
// paginas/acoes/cadastrar-animal.html e paginas/acoes/saida-lote.html.
(function () {
  const alertaCaixa = document.getElementById("alertaParceria");
  if (!alertaCaixa) return;

  function formatarData(iso) {
    if (!iso || typeof iso !== "string") return "-";
    const [ano, mes, dia] = iso.slice(0, 10).split("-");
    return `${dia}/${mes}/${ano}`;
  }

  function textoAlerta(a) {
    const base = `Lote ${a.lote}${a.parceiro ? ` (parceiro ${a.parceiro})` : ""}: ${a.animais} animais`;
    if (a.dias_restantes < 0) return `${base} — saída prevista vencida há ${-a.dias_restantes} dia(s).`;
    if (a.dias_restantes === 0) return `${base} — saída prevista para hoje.`;
    return `${base} — saída prevista em ${a.dias_restantes} dia(s) (${formatarData(a.data_prevista_saida)}).`;
  }

  async function carregarAlertas() {
    try {
      const r = await fetch("/alertasParceria");
      if (!r.ok) throw new Error(r.status);
      const { alertas } = await r.json();
      alertaCaixa.replaceChildren(...alertas.map(a => {
        const p = document.createElement("p");
        p.className = `alerta-${a.nivel}`;
        p.textContent = textoAlerta(a);
        return p;
      }));
      alertaCaixa.hidden = alertas.length === 0;
    } catch (e) {
      alertaCaixa.hidden = true;
    }
  }

  const estilo = document.createElement("style");
  estilo.textContent = `
    #alertaParceria p { margin: 0 0 6px; padding: 10px 14px; border-radius: 6px; font-weight: 600; }
    .alerta-aviso { background: #fff4d6; border-left: 4px solid #d9b25f; color: #5b4310; }
    .alerta-urgente { background: #fde4e0; border-left: 4px solid #b3392b; color: #6b1d14; }
  `;
  document.head.appendChild(estilo);

  carregarAlertas();
})();