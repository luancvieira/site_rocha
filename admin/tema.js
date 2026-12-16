/* Modo claro/escuro do editor: o mesmo do site (escolha guardada neste navegador em "ia-lamce-tema"; sem escolha, o
   do sistema). Carregado no <head>, para a página já abrir no modo certo; o botão do topo alterna. */
(function () {
  "use strict";
  var CHAVE = "ia-lamce-tema";
  var sistema = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  function guardado() {
    try { var t = localStorage.getItem(CHAVE); return t === "escuro" || t === "claro" ? t : null; } catch (e) { return null; }
  }
  function aplicar(t) {
    document.documentElement.setAttribute("data-tema", t);
    var b = document.getElementById("btn-tema");
    if (b) {
      b.setAttribute("aria-pressed", String(t === "escuro"));
      b.title = t === "escuro" ? "Mudar para o modo claro" : "Mudar para o modo escuro";
    }
  }
  aplicar(guardado() || (sistema && sistema.matches ? "escuro" : "claro"));
  if (sistema && sistema.addEventListener) {
    sistema.addEventListener("change", function (e) { if (!guardado()) aplicar(e.matches ? "escuro" : "claro"); });
  }
  document.addEventListener("DOMContentLoaded", function () {
    var b = document.getElementById("btn-tema");
    if (!b) return;
    aplicar(document.documentElement.getAttribute("data-tema"));
    b.addEventListener("click", function () {
      var t = document.documentElement.getAttribute("data-tema") === "escuro" ? "claro" : "escuro";
      try { localStorage.setItem(CHAVE, t); } catch (e) { /* sem storage: vale enquanto a página estiver aberta */ }
      aplicar(t);
    });
  });
})();
