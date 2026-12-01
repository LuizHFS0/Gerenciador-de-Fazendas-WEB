/* Barra lateral (sidebar) com navegação em acordeão.
 *
 * Inclua em cada página com:
 *   <script>window.FW_SIDEBAR_BASE = "../";</script>   (caminho relativo até a pasta front-end/)
 *   <script src="../scripts/sidebar.js"></script>
 *
 * FW_SIDEBAR_BASE por página:
 *   front-end/dashboard.html            -> ""
 *   front-end/paginas/*.html            -> "../"
 *   front-end/paginas/acoes/*.html      -> "../../"
 *
 * O script monta a sidebar dentro de #sidebar (precisa existir no HTML, vazio),
 * preenche #sidebarNav com os grupos e deixa o bloco ".usuario" como já estava
 * (o sessao.js continua responsável por montar o menu do usuário ali).
 * A ocultação de itens por perfil continua sendo feita pelo sessao.js, que já
 * esconde qualquer <a href="..."> que bata com as páginas bloqueadas do perfil.
 */
(function () {
  "use strict";

  const BASE = typeof window.FW_SIDEBAR_BASE === "string" ? window.FW_SIDEBAR_BASE : "../";

  // ---------- Mapa do menu ----------
  // href é sempre relativo à pasta front-end/ (o BASE é somado na hora de montar)
  const MENU = [
    { label: "Menu principal", href: "dashboard.html" },
    {
      label: "Animais",
      itens: [
        { label: "Cadastrar", href: "paginas/acoes/animais/cadastrar-animal.html" },
        { label: "Informações", href: "paginas/animais.html" },
        { label: "Leite", href: "paginas/leite.html" },
        { label: "Baixa", href: "paginas/acoes/animais/baixa-animal.html" },
        { label: "Reprodução", href: "paginas/acoes/animais/reproducao.html" },
        { label: "Saída de lote", href: "paginas/acoes/animais/saida-lote.html" }
      ]
    },
    {
      label: "Máquinas",
      itens: [
        { label: "Cadastrar", href: "paginas/maquinas.html#cadastrar" },
        { label: "Informações", href: "paginas/maquinas.html#informacoes" },
        { label: "Baixa", href: "paginas/maquinas.html#baixa" }
      ]
    },
    {
      label: "Estoque",
      itens: [
        { label: "Cadastrar", href: "paginas/estoque.html#cadastrar" },
        { label: "Informações", href: "paginas/estoque.html#informacoes" },
        { label: "Baixa", href: "paginas/estoque.html#baixa" }
      ]
    },
    {
      label: "Funcionários",
      itens: [
        { label: "Cadastrar", href: "paginas/funcionarios.html#cadastrar" },
        { label: "Informações", href: "paginas/funcionarios.html#informacoes" }
      ]
    },
    {
      label: "Fazenda",
      itens: [
        { label: "Informações", href: "paginas/fazenda.html" },
        { label: "Configurações", href: "paginas/configuracoes.html" },
        { label: "Gestão de Lotes", href: "paginas/lotes.html" },
        { label: "Alertas", href: "paginas/alertas.html" }
      ]
    }
  ];

  function el(tag, classe) {
    const e = document.createElement(tag);
    if (classe) e.className = classe;
    return e;
  }

  // nome do arquivo atual + hash + query, para descobrir o item ativo
  const arquivoAtual = location.pathname.split("/").pop() || "dashboard.html";
  const hashAtual = location.hash;
  const moduloAtual = new URLSearchParams(location.search).get("modulo");

  function ehAtivo(href) {
    const [caminho, resto] = href.split("#");
    const arquivoLink = caminho.split("/").pop().split("?")[0];
    // animal.html (detalhe de um animal) conta como parte de "Informações" em Animais
    if (arquivoLink === "animais.html" && arquivoAtual === "animal.html") return true;
    if (arquivoLink !== arquivoAtual) return false;
    if (caminho.includes("relatorios.html")) {
      const modLink = new URLSearchParams(caminho.split("?")[1] || href.split("?")[1] || "").get("modulo");
      return modLink === moduloAtual;
    }
    if (resto) return `#${resto}` === hashAtual;
    return true; // mesma página, sem hash específico (ex.: fazenda.html, bezerros.html)
  }

  function iconeSeta() {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 10 10");
    svg.setAttribute("aria-hidden", "true");
    svg.classList.add("nav-grupo__seta");
    svg.innerHTML = '<path d="M1 3l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>';
    return svg;
  }

  function montarSidebar() {
    const raiz = document.getElementById("sidebar");
    if (!raiz) return;

    const marca = el("div", "sidebar__marca");
    marca.textContent = "Gerenciador de Fazendas";

    const nav = el("nav", "sidebar__nav");
    nav.id = "sidebarNav";
    nav.setAttribute("aria-label", "Navegação principal");

    let grupoAtivoEl = null;

    MENU.forEach(entrada => {
      if (!entrada.itens) {
        const a = el("a", "nav-link-topo");
        a.href = BASE + entrada.href;
        a.textContent = entrada.label;
        if (ehAtivo(entrada.href)) { a.classList.add("ativo"); a.setAttribute("aria-current", "page"); }
        nav.appendChild(a);
        return;
      }

      const grupo = el("div", "nav-grupo");
      const cabecalho = el("button", "nav-grupo__cabecalho");
      cabecalho.type = "button";
      const temAtivo = entrada.itens.some(i => ehAtivo(i.href));

      const rotulo = el("span");
      rotulo.textContent = entrada.label;
      cabecalho.appendChild(rotulo);
      cabecalho.appendChild(iconeSeta());
      cabecalho.setAttribute("aria-expanded", temAtivo ? "true" : "false");

      const itensWrap = el("div", "nav-grupo__itens");
      entrada.itens.forEach(item => {
        const a = el("a");
        a.href = BASE + item.href;
        a.textContent = item.label;
        if (ehAtivo(item.href)) { a.classList.add("ativo"); a.setAttribute("aria-current", "page"); }
        itensWrap.appendChild(a);
      });

      cabecalho.addEventListener("click", () => {
        const abrir = cabecalho.getAttribute("aria-expanded") !== "true";
        // só um grupo aberto por vez
        nav.querySelectorAll(".nav-grupo__cabecalho").forEach(outro => {
          outro.setAttribute("aria-expanded", "false");
          outro.nextElementSibling.style.maxHeight = "";
        });
        if (abrir) {
          cabecalho.setAttribute("aria-expanded", "true");
          itensWrap.style.maxHeight = itensWrap.scrollHeight + "px";
        }
      });

      grupo.append(cabecalho, itensWrap);
      nav.appendChild(grupo);

      if (temAtivo) grupoAtivoEl = { cabecalho, itensWrap };
    });

    raiz.append(marca, nav);

    // mantém o bloco .usuario (sessao.js monta o menu do usuário nele) dentro do rodapé
    const usuario = document.querySelector(".usuario");
    if (usuario) {
      const rodape = el("div", "sidebar__rodape");
      rodape.appendChild(usuario); // move o bloco existente; o sessao.js continua montando o menu nele
      raiz.appendChild(rodape);
    }

    // abre o grupo da página atual já expandido
    if (grupoAtivoEl) {
      grupoAtivoEl.cabecalho.setAttribute("aria-expanded", "true");
      grupoAtivoEl.itensWrap.style.maxHeight = grupoAtivoEl.itensWrap.scrollHeight + "px";
    }
  }

  // ---------- menu mobile (abrir/fechar + fundo escuro) ----------
  function montarMobile() {
    const sidebar = document.getElementById("sidebar");
    const botao = document.getElementById("btnAbrirMenu");
    const fundo = document.getElementById("sidebarFundo");
    if (!sidebar || !botao || !fundo) return;

    function abrir() {
      sidebar.classList.add("aberta");
      fundo.classList.add("visivel");
      botao.setAttribute("aria-expanded", "true");
    }
    function fechar() {
      sidebar.classList.remove("aberta");
      fundo.classList.remove("visivel");
      botao.setAttribute("aria-expanded", "false");
    }
    botao.addEventListener("click", () => (sidebar.classList.contains("aberta") ? fechar() : abrir()));
    fundo.addEventListener("click", fechar);
    sidebar.querySelectorAll("a").forEach(a => a.addEventListener("click", fechar));
  }

  document.addEventListener("DOMContentLoaded", () => {
    montarSidebar();
    montarMobile();
  });
})();