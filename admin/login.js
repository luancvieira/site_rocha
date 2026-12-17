/* Login do editor do site IA-LAMCE (admin/).

   Este é o único arquivo do editor que decide quem entra: o editor (admin.js) só usa as duas funções de
   window.IA_LAMCE_EDITOR_LOGIN, abaixo. Para usar o login de um servidor (o do LAMCE, por exemplo), troque este arquivo
   por outro com as mesmas funções; o resto do editor não muda. Se ele faltar ou der erro, o editor avisa e não entra.

     iniciar()               -> Promise<{papel: nome}>  prepara o login e devolve os acessos que existem ("geral" é o
                                                         Admin geral; os demais, ids de grupo). Pode devolver {} se o
                                                         servidor não informar. Se o login não puder funcionar, lança
                                                         um Error com a mensagem para a tela.
     entrar(usuario, senha)  -> Promise<{papel, nome, credencial}>
                                                         confere usuário e senha; se não conferirem, lança um Error
                                                         com a mensagem para a tela. credencial é o que o editor usa
                                                         para ler e gravar no repositório (objeto Repositorio de
                                                         admin.js): hoje, o token do GitHub.

   Este login padrão não precisa de servidor: acessos.json, criado por gerador/admin_acessos.py, guarda para cada
   acesso o hash do usuário e uma cópia cifrada do token do GitHub (AES-GCM, com a chave derivada de "usuário:senha"
   por PBKDF2-SHA256; o papel entra como dado autenticado). Usuário e senha abrem essa cópia, e o usuário define o
   acesso. O token fica só na memória da página.
*/
(function () {
  "use strict";
  let acessos = null;   // acessos.json

  function bytes(b64) {
    const bin = atob(String(b64).replace(/\s/g, ""));
    const u = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
    return u;
  }
  // usuário -> hash que identifica o acesso em acessos.json (o nome do usuário não fica escrito lá)
  async function hashUsuario(usuario) {
    const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`ia-lamce:${usuario}`));
    return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
  }
  // usuário e senha -> token (falha se a senha estiver errada)
  async function abrirToken(registro, usuario, senha, papel) {
    const te = new TextEncoder();
    const base = await crypto.subtle.importKey("raw", te.encode(`${usuario}:${senha}`), "PBKDF2", false, ["deriveKey"]);
    const chave = await crypto.subtle.deriveKey(
      { name: "PBKDF2", hash: "SHA-256", salt: bytes(registro.sal), iterations: registro.iteracoes },
      base, { name: "AES-GCM", length: 256 }, false, ["decrypt"]);
    const claro = await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: bytes(registro.iv), additionalData: te.encode(`ia-lamce:${papel}`) },
      chave, bytes(registro.dados));
    return new TextDecoder().decode(new Uint8Array(claro));
  }

  window.IA_LAMCE_EDITOR_LOGIN = {
    async iniciar() {
      if (!window.crypto || !crypto.subtle) {
        throw new Error("Abra o editor pelo endereço do site (https://…); assim o navegador permite o login.");
      }
      try {
        const r = await fetch(`acessos.json?t=${Date.now()}`, { cache: "no-store" });
        if (!r.ok) throw new Error(String(r.status));
        acessos = await r.json();
      } catch (e) {
        acessos = null;
      }
      if (!acessos || !acessos.papeis || !Object.keys(acessos.papeis).length) {
        acessos = null;
        throw new Error("O editor ainda não foi configurado: falta o arquivo admin/acessos.json (ver o README do repositório).");
      }
      const nomes = {};
      for (const [papel, registro] of Object.entries(acessos.papeis)) nomes[papel] = registro.nome || papel;
      return nomes;
    },

    async entrar(usuario, senha) {
      if (!acessos) throw new Error("O login ainda não está pronto. Recarregue a página.");
      const u = String(usuario).trim().toLowerCase();
      const h = await hashUsuario(u);
      const papel = Object.keys(acessos.papeis).find((id) => acessos.papeis[id].usuario === h);
      if (papel) {
        try {
          const credencial = await abrirToken(acessos.papeis[papel], u, senha, papel);
          return { papel, nome: acessos.papeis[papel].nome || papel, credencial };
        } catch (e) { /* senha errada: a mesma mensagem do usuário desconhecido */ }
      }
      throw new Error("Usuário ou senha incorretos.");
    },
  };
})();
