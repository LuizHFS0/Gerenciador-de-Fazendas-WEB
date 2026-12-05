const API = "";
const $ = id => document.getElementById(id);

$("btnCancelar").addEventListener("click", () => {
  window.location.href = "estoque.html";
});

$("formCadastro").addEventListener("submit", async e => {
  e.preventDefault();

  const nome = $("nome").value.trim();
  if (!nome) {
    mostrarErro("Preencha o nome do item.");
    return;
  }

  try {
    const resposta = await fetch(`${API}/cadastrarItem`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        nome,
        categoria: $("categoria").value.trim(),
        unidade: $("unidade").value,
        quantidade: Number($("quantidade").value || 0),
        estoque_minimo: Number($("minimo").value || 0),
        localizacao: $("localizacao").value.trim(),
        observacoes: $("observacoes").value.trim()
      })
    });

    if (!resposta.ok) {
      const erro = await resposta.json().catch(() => ({}));
      throw new Error(erro.detail || "Erro ao cadastrar o item.");
    }

    window.location.href = "estoque.html";
  } catch (erro) {
    mostrarErro(erro.message);
  }
});

function mostrarErro(mensagem) {
  $("erroCadastro").textContent = mensagem;
  $("erroCadastro").hidden = false;
}