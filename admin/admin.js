/* Editor do site IA-LAMCE (admin/).

   Funciona no próprio GitHub Pages, sem servidor:
   - acessos.json guarda, para cada acesso (admin geral e um por grupo), o hash do usuário e uma cópia cifrada
     (AES-GCM, com a chave derivada de usuário e senha por PBKDF2) do token do GitHub que grava no repositório.
     Usuário e senha abrem essa cópia; o usuário define o acesso. O token fica só na memória desta página: recarregar
     ou Sair pede usuário e senha de novo. acessos.json é criado por gerador/admin_acessos.py.
   - Com o token, o editor lê conteudo/<página>.json pela API do GitHub. Ao salvar, grava o JSON e as imagens novas
     num único commit; o workflow do repositório (.github/workflows/publicar.yml) gera e publica o site em 1–2 min.
   - Cada acesso vê só a sua parte (o admin geral vê também os grupos). Como o token é o mesmo, essa separação é da
     interface. A restrição de verdade virá com o servidor do LAMCE, que vai conferir o login e gravar os arquivos:
     nesse dia, só o objeto Repositorio (abaixo) precisa mudar.
*/
"use strict";

// ---------------- configuração ----------------
const CFG = window.EDITOR_CONFIG || {};
const [DONO, REPO] = String(CFG.repositorio || "").split("/");
const RAMO = CFG.ramo || "main";
const PARAMS = new URLSearchParams(location.search);
const LOCAL = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
// outro endereço da API só em testes no próprio computador (?api=... ou api_local no config.js do servidor de teste)
const API = (LOCAL && (PARAMS.get("api") || CFG.api_local)) || "https://api.github.com";
const RESERVADOS = new Set(["sobre", "login", "admin", "comum", "img", "index", "geral"]);   // não podem ser id de grupo
const FOTO_PADRAO = "../comum/img/modelo/pessoa.svg";
const FORMATACAO = "Aceita **negrito**, *itálico* e [texto](https://link).";

// ---------------- utilidades ----------------
const $ = (s) => document.querySelector(s);
function el(tag, props = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k.startsWith("on") && typeof v === "function") e.addEventListener(k.slice(2), v);
    else if (["value", "checked", "open", "disabled", "hidden", "required"].includes(k)) e[k] = v;
    else e.setAttribute(k, v === true ? "" : String(v));
  }
  for (const f of filhos.flat(Infinity)) if (f != null && f !== false) e.append(f instanceof Node ? f : String(f));
  return e;
}
function b64ParaBytes(s) {
  const bin = atob(String(s).replace(/\s/g, ""));
  const u = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  return u;
}
function bytesParaB64(u) {
  let s = "";
  for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000));
  return btoa(s);
}
const texto = (bytes) => new TextDecoder().decode(bytes);
const espera = (ms) => new Promise((ok) => setTimeout(ok, ms));
function slug(t, sep = "-") {
  const s = String(t || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, sep);
  return s.split(sep).filter(Boolean).join(sep);
}
function idUnico(base, usados) {
  base = base || "item";
  let id = base;
  for (let n = 2; usados.has(id); n++) id = `${base}-${n}`;
  return id;
}
const paraISO = (v) => { const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(v || ""); return m ? `${m[3]}-${m[2]}-${m[1]}` : ""; };
const deISO = (v) => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v || ""); return m ? `${m[3]}/${m[2]}/${m[1]}` : ""; };
const hoje = () => { const d = new Date(); return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}/${d.getFullYear()}`; };

// ---------------- estado ----------------
let token = null;            // só na memória
let acessos = null;          // acessos.json
let papel = null;            // acesso que entrou: "geral" ou o id de um grupo
let alvo = null;             // página em edição: "geral" ou o id de um grupo (o admin geral pode trocar)
let geral = null;            // conteudo/geral.json (nomes dos grupos)
let dados = null;            // conteúdo em edição
let original = "";           // JSON do conteúdo como foi lido (ou salvo por último)
let lido = null;             // {commit, arvore, arquivos: Map(caminho -> sha), sha: sha do arquivo em edição}
let refsLidas = new Set();   // imagens (caminhos no repositório) usadas no conteúdo lido
const pendentes = new Map(); // caminho -> {b64, sha}: imagens escolhidas e ainda não gravadas
const previas = new Map();   // caminho -> endereço (blob:) para mostrar as imagens escolhidas
let abertos = new WeakSet(); // itens abertos nas listas
let salvando = false;
let acompanhamento = 0;      // acompanhamento da publicação em curso (um novo salvamento cancela o anterior)

// ---------------- repositório (GitHub) ----------------
// Para o servidor do LAMCE, troque este objeto por um que fale com o servidor (mesmas funções).
const Repositorio = {
  async api(caminho, { metodo = "GET", corpo } = {}) {
    let r;
    try {
      r = await fetch(`${API}/repos/${DONO}/${REPO}${caminho}`, {
        method: metodo,
        cache: "no-store",
        headers: {
          Accept: "application/vnd.github+json",
          Authorization: `Bearer ${token}`,
          "X-GitHub-Api-Version": "2022-11-28",
          ...(corpo ? { "Content-Type": "application/json" } : {}),
        },
        body: corpo ? JSON.stringify(corpo) : undefined,
      });
    } catch (e) {
      throw Object.assign(new Error("sem conexão com o GitHub"), { status: 0 });
    }
    if (!r.ok) {
      let msg = "";
      try { msg = (await r.json()).message || ""; } catch (e) { /* resposta sem JSON */ }
      throw Object.assign(new Error(msg || `erro ${r.status}`), { status: r.status });
    }
    return r.json();
  },
  // commit atual do ramo publicado e a lista de arquivos (caminho -> sha)
  async estado() {
    const ref = await this.api(`/git/ref/heads/${RAMO}`);
    const commit = await this.api(`/git/commits/${ref.object.sha}`);
    const arv = await this.api(`/git/trees/${commit.tree.sha}?recursive=1`);
    return { commit: ref.object.sha, arvore: commit.tree.sha,
      arquivos: new Map(arv.tree.filter((x) => x.type === "blob").map((x) => [x.path, x.sha])) };
  },
  async ler(sha) {
    return b64ParaBytes((await this.api(`/git/blobs/${sha}`)).content);
  },
  // grava num único commit: [{caminho, texto} | {caminho, b64} | {caminho, apagar: true}]. conferir(estado) é chamado
  // com o estado atual do repositório antes de gravar e lança um erro se houver conflito.
  async gravar(arquivos, mensagem, conferir) {
    for (let tentativa = 1; ; tentativa++) {
      const atual = await this.estado();
      conferir(atual);
      const arvore = [];
      for (const a of arquivos) {
        if (a.apagar) {
          if (atual.arquivos.has(a.caminho)) arvore.push({ path: a.caminho, mode: "100644", type: "blob", sha: null });
        } else if (a.novo && atual.arquivos.has(a.caminho)) {
          continue;   // arquivo que só é criado se ainda não existir
        } else if (a.texto != null) {
          arvore.push({ path: a.caminho, mode: "100644", type: "blob", content: a.texto });
        } else {
          if (!a.sha) a.sha = (await this.api("/git/blobs", { metodo: "POST", corpo: { content: a.b64, encoding: "base64" } })).sha;
          arvore.push({ path: a.caminho, mode: "100644", type: "blob", sha: a.sha });
        }
      }
      const nova = await this.api("/git/trees", { metodo: "POST", corpo: { base_tree: atual.arvore, tree: arvore } });
      const commit = await this.api("/git/commits", { metodo: "POST",
        corpo: { message: mensagem, tree: nova.sha, parents: [atual.commit] } });
      try {
        await this.api(`/git/refs/heads/${RAMO}`, { metodo: "PATCH", corpo: { sha: commit.sha, force: false } });
        return commit.sha;
      } catch (e) {
        if (e.status !== 422 || tentativa >= 3) throw e;   // 422: outra gravação entrou no meio; tenta de novo
      }
    }
  },
  // o commit publicado já inclui o nosso?
  async inclui(publicado, nosso) {
    if (publicado === nosso) return true;
    try {
      const c = await this.api(`/compare/${nosso}...${publicado}`);
      return c.status === "ahead" || c.status === "identical";
    } catch (e) {
      return false;
    }
  },
};

function mensagemErro(e) {
  if (e.status === 401) return "O token do editor não vale mais (expirou ou foi revogado). Quem administra o repositório precisa criar outro e rodar gerador/admin_acessos.py.";
  if (e.status === 403) return `O GitHub recusou o acesso (${e.message}). Confira as permissões do token.`;
  if (e.status === 404) return "Repositório ou arquivo não encontrado (confira admin/config.js e as permissões do token).";
  if (e.status === 0) return "Sem conexão com o GitHub. Confira a internet e tente de novo.";
  return `Erro: ${e.message}`;
}

// usuário -> hash que identifica o acesso em acessos.json (o nome do usuário não fica escrito lá)
async function hashUsuario(usuario) {
  const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`ia-lamce:${usuario}`));
  return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
// usuário e senha -> token (AES-GCM com chave PBKDF2-SHA256 de "usuário:senha"; o papel entra como dado autenticado)
async function abrirToken(registro, usuario, senha, p) {
  const te = new TextEncoder();
  const base = await crypto.subtle.importKey("raw", te.encode(`${usuario}:${senha}`), "PBKDF2", false, ["deriveKey"]);
  const chave = await crypto.subtle.deriveKey(
    { name: "PBKDF2", hash: "SHA-256", salt: b64ParaBytes(registro.sal), iterations: registro.iteracoes },
    base, { name: "AES-GCM", length: 256 }, false, ["decrypt"]);
  const claro = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: b64ParaBytes(registro.iv), additionalData: te.encode(`ia-lamce:${p}`) },
    chave, b64ParaBytes(registro.dados));
  return texto(new Uint8Array(claro));
}

// ---------------- conteúdo: formato, ids e imagens ----------------
const nomeGrupo = (id) => ((geral && geral.grupos) || []).find((g) => g.id === id)?.nome || id;
const nomeAlvo = (a) => (a === "geral" ? "Sobre nós e grupos" : nomeGrupo(a));
const pessoaVazia = () => ({ id: "", nome: "", foto: "", bio: "", lattes: "", linkedin: "" });
const esqueletoGrupo = () => ({ descricao: [], expertise: [], coordenador: null, equipe: [], artigos: [], revisao: [],
  completos: [], resumos: [], postagens: [] });
const novoTrabalho = (comFigura) => () => ({ id: "", ano: new Date().getFullYear(), titulo: "", autores: [], veiculo: "",
  doi: "", links: [], ...(comFigura ? { figura: "", credito: "" } : {}), abstract: "", idioma: "en" });

function paragrafos(v) {
  return Array.isArray(v) ? v : v ? [String(v)] : [];
}
// completa o que faltar no conteúdo lido, para o formulário ter onde escrever
function normalizar(a, d) {
  d = d && typeof d === "object" ? d : {};
  if (a === "geral") {
    d.titulo ??= "IA-LAMCE"; d.descricao ??= ""; d.sobre = paragrafos(d.sobre);
    d.grupos ||= []; d.parceiros ||= []; d.linkedin ||= []; d.login_dados ??= "";
    return d;
  }
  const base = esqueletoGrupo();
  for (const k of Object.keys(base)) if (d[k] == null) d[k] = base[k];
  d.descricao = paragrafos(d.descricao);
  d.coordenador = { ...pessoaVazia(), papel: "Coordenador", ...(d.coordenador || {}) };
  for (const p of d.equipe) for (const [k, v] of Object.entries(pessoaVazia())) p[k] ??= v;
  for (const x of [...d.artigos, ...d.revisao, ...d.completos, ...d.resumos]) { x.autores ||= []; x.links ||= []; }
  for (const p of d.postagens) {
    p.tags ||= []; p.paragrafos = paragrafos(p.paragrafos); p.prazos ||= []; p.links ||= []; p.imagem ??= null;
  }
  return d;
}

const membros = () => (dados ? [dados.coordenador, ...(dados.equipe || [])] : []).filter((p) => p && p.nome);
const opcoesMembros = (vazio) => () => [["", vazio], ...membros().filter((p) => p.id).map((p) => [p.id, p.nome])];

function idMembro(p) {
  if (p.id || !String(p.nome || "").trim()) return;
  const partes = slug(p.nome, "_").split("_").filter((x) => !["da", "de", "do", "das", "dos", "e"].includes(x));
  const base = partes.length > 1 ? `${partes[0]}_${partes[partes.length - 1]}` : partes[0];
  p.id = idUnico(base, new Set(membros().map((x) => x.id).filter(Boolean)));
}
function idTrabalho(t) {
  if (t.id || !String(t.titulo || "").trim()) return;
  const usados = new Set([...dados.artigos, ...dados.revisao, ...dados.completos].map((x) => x.id).filter(Boolean));
  t.id = idUnico(slug(t.titulo).split("-").slice(0, 5).join("-"), usados);
}
function idPostagem(p) {
  if (p.id || !String(p.titulo || "").trim()) return;
  p.id = idUnico(slug(p.titulo).split("-").slice(0, 6).join("-"), new Set(dados.postagens.map((x) => x.id).filter(Boolean)));
}
function idGrupo(g) {
  if (g.id || !String(g.nome || "").trim()) return;
  g.id = idUnico(slug(g.nome, "_"), new Set([...RESERVADOS, ...dados.grupos.map((x) => x.id).filter(Boolean)]));
}
function completarIds() {
  if (alvo === "geral") { dados.grupos.forEach(idGrupo); return; }
  membros().forEach(idMembro);
  [...dados.artigos, ...dados.revisao, ...dados.completos].forEach(idTrabalho);
  dados.postagens.forEach(idPostagem);
}
// itens sem o campo principal (não aparecem no site)
function incompletos() {
  const sem = (lista, k) => (lista || []).filter((x) => !String(x[k] || "").trim()).length;
  if (alvo === "geral") return sem(dados.grupos, "nome") + sem(dados.parceiros, "sigla");
  return sem(dados.expertise, "titulo") + sem(dados.equipe, "nome") + sem(dados.artigos, "titulo") + sem(dados.revisao, "titulo")
    + sem(dados.completos, "titulo") + sem(dados.resumos, "titulo") + sem(dados.postagens, "titulo");
}

// imagens: no conteúdo só vai o nome do arquivo; o arquivo fica em imagens/<grupo>/<pasta>/ (ou imagens/comum/<pasta>/)
function caminhoRepo(valor, pasta) {
  if (!valor || valor.includes("/")) return null;   // vazio, ou caminho fora das pastas do editor (imagens provisórias)
  return alvo === "geral" ? `imagens/comum/${pasta}/${valor}` : `imagens/${alvo}/${pasta}/${valor}`;
}
function urlPrevia(valor, pasta) {
  const c = caminhoRepo(valor, pasta);
  if (c && previas.has(c)) return previas.get(c);
  const pastaSite = alvo === "geral" ? "sobre" : alvo;
  if (valor.includes("/")) return new URL(valor, new URL(`../${pastaSite}/`, location.href)).href;
  return alvo === "geral" ? `../comum/img/${pasta}/${valor}` : `../${alvo}/img/${pasta}/${valor}`;
}
// imagem que ainda não está no site publicado (salva há pouco): mostra a do repositório
async function previaPelaAPI(img, caminho) {
  if (!caminho || img.dataset.api || !lido || !lido.arquivos.has(caminho)) return;
  img.dataset.api = "1";
  try {
    const bytes = await Repositorio.ler(lido.arquivos.get(caminho));
    const tipo = caminho.endsWith(".svg") ? "image/svg+xml" : caminho.endsWith(".png") ? "image/png" : "image/jpeg";
    const url = URL.createObjectURL(new Blob([bytes], { type: tipo }));
    previas.set(caminho, url);
    img.src = url;
  } catch (e) { /* fica sem prévia */ }
}
function imagensUsadas() {
  const refs = new Set();
  const add = (v, pasta) => { const c = caminhoRepo(v, pasta); if (c) refs.add(c); };
  if (alvo === "geral") dados.parceiros.forEach((p) => add(p.logo, "parceiros"));
  else {
    membros().forEach((p) => add(p.foto, "equipe"));
    [...dados.artigos, ...dados.revisao].forEach((t) => add(t.figura, "artigos"));
    dados.postagens.forEach((p) => p.imagem && add(p.imagem.arquivo, "newsletter"));
  }
  return refs;
}

function carregarImagem(arquivo) {
  return new Promise((ok, falha) => {
    const url = URL.createObjectURL(arquivo);
    const im = new Image();
    im.onload = () => ok({ im, url });
    im.onerror = () => { URL.revokeObjectURL(url); falha(new Error("formato não reconhecido")); };
    im.src = url;
  });
}
function dimensoesSVG(t) {
  const tag = (/<svg\b[^>]*>/i.exec(t) || [""])[0];
  const w = /\swidth="([\d.]+)(?:px)?"/.exec(tag), h = /\sheight="([\d.]+)(?:px)?"/.exec(tag);
  if (w && h) return [Math.round(+w[1]), Math.round(+h[1])];
  const vb = /\sviewBox="[\d.-]+[ ,]+[\d.-]+[ ,]+([\d.]+)[ ,]+([\d.]+)"/.exec(tag);
  return vb ? [Math.round(+vb[1]), Math.round(+vb[2])] : [0, 0];
}
// prepara a imagem escolhida: foto (quadrada, 360 px), figura (até 1200 px de largura), post (até 1280 px) ou
// logo (até 200 px de altura, PNG; SVG vai como está). Devolve bytes, extensão, dimensões e o hash do conteúdo.
async function processarImagem(arquivo, formato) {
  let bytes, ext, largura, altura;
  if (formato === "logo" && (arquivo.type === "image/svg+xml" || /\.svg$/i.test(arquivo.name))) {
    bytes = new Uint8Array(await arquivo.arrayBuffer());
    const t = texto(bytes);
    if (!/<svg[\s>]/i.test(t)) throw new Error("o arquivo não parece um SVG");
    [largura, altura] = dimensoesSVG(t);
    ext = "svg";
  } else {
    if (arquivo.size > 40e6) throw new Error("arquivo grande demais");
    const { im, url } = await carregarImagem(arquivo);
    let sw = im.naturalWidth, sh = im.naturalHeight, sx = 0, sy = 0;
    if (!sw || !sh) throw new Error("imagem vazia");
    if (formato === "foto") {   // quadrado central, um pouco acima do meio (rosto)
      const lado = Math.min(sw, sh);
      sx = (sw - lado) / 2; sy = (sh - lado) * 0.3; sw = sh = lado;
      largura = altura = Math.min(360, lado);
    } else {
      const escala = formato === "logo" ? Math.min(1, 200 / sh) : Math.min(1, (formato === "post" ? 1280 : 1200) / sw);
      largura = Math.max(1, Math.round(sw * escala)); altura = Math.max(1, Math.round(sh * escala));
    }
    const c = document.createElement("canvas");
    c.width = largura; c.height = altura;
    const g = c.getContext("2d");
    const png = formato === "logo";
    if (!png) { g.fillStyle = "#fff"; g.fillRect(0, 0, largura, altura); }   // JPEG não tem transparência
    g.imageSmoothingEnabled = true; g.imageSmoothingQuality = "high";
    g.drawImage(im, sx, sy, sw, sh, 0, 0, largura, altura);
    URL.revokeObjectURL(url);
    const blob = await new Promise((ok) => c.toBlob(ok, png ? "image/png" : "image/jpeg", 0.86));
    if (!blob) throw new Error("não foi possível converter a imagem");
    bytes = new Uint8Array(await blob.arrayBuffer());
    ext = png ? "png" : "jpg";
  }
  const hash = [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))].slice(0, 3)
    .map((b) => b.toString(16).padStart(2, "0")).join("");
  const tipo = ext === "svg" ? "image/svg+xml" : ext === "png" ? "image/png" : "image/jpeg";
  return { b64: bytesParaB64(bytes), ext, largura, altura, hash, url: URL.createObjectURL(new Blob([bytes], { type: tipo })) };
}

// ---------------- formulário ----------------
let seq = 0;
function mudou() { atualizarBarra(); }
const sujo = () => dados != null && JSON.stringify(dados) !== original;

// um campo ligado a obj[d.chave]. Tipos: linha, url, doi, numero, area, paragrafos, data, escolha, marca, etiquetas,
// imagem, par (dois campos lado a lado), linhas (lista curta, uma linha por item) e objeto (grupo de campos)
function campo(obj, d, ctx = {}) {
  if (d.tipo === "par") return el("div", { class: "grade2" }, d.campos.map((x) => campo(obj, x, ctx)));
  if (d.tipo === "linhas") return campoLinhas(obj, d, ctx);
  if (d.tipo === "objeto") return campoObjeto(obj, d, ctx);
  const id = `c${++seq}`;
  const caixa = el("div", { class: `campo${d.tipo === "marca" ? " marca" : ""}` });
  const rotulo = el("label", { for: id, class: ctx.compacto ? "sr" : null }, d.rotulo,
    d.obrigatorio ? el("span", { class: "obrig", title: "obrigatório" }, " *") : null);
  const exemplo = d.exemplo || (ctx.compacto ? d.rotulo : null);
  const definir = (v) => { obj[d.chave] = v; mudou(); };
  let entrada;
  switch (d.tipo) {
    case "linha": case "url": case "doi":
      entrada = el("input", { id, type: d.tipo === "url" ? "url" : "text", value: obj[d.chave] ?? "", placeholder: exemplo,
        required: d.obrigatorio, spellcheck: d.tipo === "linha" ? null : "false" });
      entrada.addEventListener("input", () => definir(d.tipo === "doi"
        ? entrada.value.trim().replace(/^(https?:\/\/)?(dx\.)?doi\.org\//i, "") : entrada.value));
      break;
    case "numero":
      entrada = el("input", { id, type: "number", value: obj[d.chave] ?? "", placeholder: exemplo, min: 1900, max: 2100, step: 1 });
      entrada.addEventListener("input", () => definir(entrada.value === "" ? "" : Number(entrada.value)));
      break;
    case "area": case "paragrafos": {
      const v = obj[d.chave];
      entrada = el("textarea", { id, rows: d.linhas || 3, placeholder: exemplo, required: d.obrigatorio,
        value: d.tipo === "paragrafos" ? paragrafos(v).join("\n\n") : v ?? "" });
      entrada.addEventListener("input", () => definir(d.tipo === "paragrafos"
        ? entrada.value.split(/\n\s*\n/).map((s) => s.trim()).filter(Boolean) : entrada.value));
      break;
    }
    case "data":
      entrada = el("input", { id, type: "date", value: paraISO(obj[d.chave]), required: d.obrigatorio });
      entrada.addEventListener("input", () => definir(deISO(entrada.value)));
      break;
    case "escolha": {
      entrada = el("select", { id });
      const preencher = () => {   // as opções (por exemplo, a equipe) podem ter mudado
        const atual = obj[d.chave] ?? "";
        const ops = d.opcoes();
        if (!ops.some(([v]) => v === atual)) ops.push([atual, `(não está mais na equipe: ${atual})`]);
        entrada.replaceChildren(...ops.map(([v, r]) => el("option", { value: v }, r)));
        entrada.value = atual;
      };
      preencher();
      entrada.addEventListener("focus", preencher);
      entrada.addEventListener("change", () => definir(entrada.value));
      break;
    }
    case "marca":
      entrada = el("input", { id, type: "checkbox", checked: !!obj[d.chave] });
      entrada.addEventListener("change", () => definir(entrada.checked));
      caixa.append(entrada, rotulo);
      return caixa;
    case "etiquetas":
      entrada = el("input", { id, type: "text", value: (obj[d.chave] || []).join(", "), placeholder: exemplo });
      entrada.addEventListener("input", () => definir(entrada.value.split(",").map((s) => s.trim()).filter(Boolean)));
      break;
    case "imagem":
      entrada = campoImagem(obj, d, ctx, id);
      break;
    default:
      throw new Error(`tipo de campo desconhecido: ${d.tipo}`);
  }
  if (d.aoSair) entrada.addEventListener("focusout", () => { d.aoSair(obj, ctx); mudou(); });
  caixa.append(rotulo, entrada);
  const ajuda = [d.tipo === "paragrafos" ? "Separe os parágrafos com uma linha em branco." : null,
    d.formatacao ? FORMATACAO : null, d.ajuda].filter(Boolean).join(" ");
  if (ajuda && !ctx.compacto) caixa.append(el("p", { class: "ajuda" }, ajuda));
  return caixa;
}

function campoImagem(obj, d, ctx, id) {
  const previa = el("img", { class: "previa", alt: "" });
  const nome = el("span", { class: "nome-arq" });
  const arquivo = el("input", { id, type: "file", class: "oculto",
    accept: d.formato === "logo" ? "image/png,image/jpeg,image/webp,image/svg+xml,.svg" : "image/png,image/jpeg,image/webp" });
  const escolher = el("button", { type: "button", onclick: () => arquivo.click() }, "Escolher imagem…");
  const tirar = el("button", { type: "button", onclick: () => {
    obj[d.chave] = ""; if (d.dimensoes) d.dimensoes(obj, 0, 0); mostrar(); mudou();
  } }, "Tirar");
  function mostrar() {
    const v = obj[d.chave] || "";
    nome.textContent = v ? v.split("/").pop() : "sem imagem";
    delete previa.dataset.api;
    previa.hidden = !v && !d.padrao;
    if (v || d.padrao) previa.src = v ? urlPrevia(v, d.pasta) : d.padrao;
    tirar.hidden = !v;
  }
  previa.addEventListener("error", () => previaPelaAPI(previa, caminhoRepo(obj[d.chave], d.pasta)));
  arquivo.addEventListener("change", async () => {
    const f = arquivo.files[0];
    arquivo.value = "";
    if (!f) return;
    escolher.disabled = true;
    nome.textContent = "preparando a imagem…";
    try {
      const r = await processarImagem(f, d.formato);
      const nomeArq = `${(d.base && d.base(obj, ctx)) || d.pasta}`.slice(0, 40) + `-${r.hash}.${r.ext}`;
      const c = caminhoRepo(nomeArq, d.pasta);
      pendentes.set(c, { b64: r.b64 });
      previas.set(c, r.url);
      obj[d.chave] = nomeArq;
      if (d.dimensoes) d.dimensoes(obj, r.largura, r.altura);
      mudou();
    } catch (e) {
      alert(`Não foi possível usar esta imagem (${e.message}).`);
    }
    escolher.disabled = false;
    mostrar();
  });
  mostrar();
  return el("div", { class: `imagem ${d.formato}` }, previa,
    el("div", { class: "imagem-info" }, nome, el("div", { class: "botoes" }, escolher, tirar)), arquivo);
}

function botao(rotulo, titulo, acao, { desativado = false, classe = null } = {}) {
  return el("button", { type: "button", title: titulo, "aria-label": titulo, disabled: desativado, class: classe,
    onclick: (e) => { e.preventDefault(); e.stopPropagation(); acao(); } }, rotulo);
}
function botoesItem(arr, i, redesenhar, nome) {
  const mover = (delta) => () => {
    [arr[i], arr[i + delta]] = [arr[i + delta], arr[i]];
    redesenhar(); mudou();
  };
  return el("span", { class: "acoes-item" },
    botao("↑", "Mover para cima", mover(-1), { desativado: i === 0 }),
    botao("↓", "Mover para baixo", mover(1), { desativado: i === arr.length - 1 }),
    botao("✕", "Remover", () => {
      const n = typeof nome === "function" ? nome() : nome;
      if (!confirm(n ? `Remover “${n}”?` : "Remover este item?")) return;
      arr.splice(i, 1); redesenhar(); mudou();
    }, { classe: "remover" }));
}

// lista curta: autores, links, datas
function campoLinhas(obj, d, ctx) {
  if (!Array.isArray(obj[d.chave])) obj[d.chave] = [];
  const arr = obj[d.chave];
  const linhas = el("div", { class: "linhas" });
  function desenhar() {
    linhas.replaceChildren(...arr.map((item, i) => el("div", { class: "linha" },
      d.item.map((sub) => campo(item, sub, { ...ctx, compacto: true })),
      botoesItem(arr, i, desenhar, () => d.item.map((s) => item[s.chave]).find((v) => typeof v === "string" && v.trim())))));
  }
  const focarUltima = () => { const u = linhas.lastElementChild; if (u) u.querySelector("input, select")?.focus(); };
  const caixa = el("div", { class: "campo" }, el("span", { class: "rotulo" }, d.rotulo), linhas,
    el("button", { type: "button", class: "adicionar", onclick: () => { arr.push(d.novo()); desenhar(); mudou(); focarUltima(); } },
      `+ ${d.adicionar}`),
    d.colar ? el("button", { type: "button", class: "adicionar", onclick: () => {
      const t = prompt("Cole os autores, separados por ponto e vírgula (;):");
      if (!t) return;
      t.split(";").map((s) => s.trim()).filter(Boolean).forEach((nome) => arr.push({ nome, membro: "" }));
      desenhar(); mudou();
    } }, "Colar lista de autores") : null,
    d.ajuda ? el("p", { class: "ajuda" }, d.ajuda) : null);
  desenhar();
  return caixa;
}

// grupo de campos (por exemplo, a imagem de uma postagem); opcional: pode ser tirado (fica null)
function campoObjeto(obj, d, ctx) {
  const caixa = el("div", { class: "campo objeto" });
  function desenhar() {
    caixa.replaceChildren(el("span", { class: "rotulo" }, d.rotulo));
    const o = obj[d.chave];
    if (!o) {
      caixa.append(el("button", { type: "button", class: "adicionar",
        onclick: () => { obj[d.chave] = d.novo(); desenhar(); mudou(); } }, `+ ${d.adicionar}`));
      return;
    }
    caixa.append(el("div", { class: "sub" }, d.campos.map((x) => campo(o, x, ctx))));
    if (d.opcional) caixa.append(el("button", { type: "button", class: "adicionar",
      onclick: () => { obj[d.chave] = null; desenhar(); mudou(); } }, `Tirar ${d.rotulo.toLowerCase()}`));
  }
  desenhar();
  return caixa;
}

// lista de itens grandes (membros, artigos, postagens…): cada item abre e fecha
function listaItens(arr, s, contador) {
  const itens = el("div", { class: "itens" });
  const tituloDe = (x) => String(s.tituloItem(x) || "").trim();
  function desenhar() {
    contador.textContent = `(${arr.length})`;
    itens.replaceChildren(...arr.map((item, i) => {
      const rot = el("span", { class: "titulo-item" });
      const atualizar = () => { const t = tituloDe(item); rot.textContent = t || "(sem título)"; rot.classList.toggle("vazio", !t); };
      atualizar();
      const det = el("details", { class: "item", open: abertos.has(item) },
        el("summary", {}, rot, botoesItem(arr, i, desenhar, () => tituloDe(item))),
        el("div", { class: "corpo-item" }, s.item.map((c) => campo(item, c, { item }))));
      det.addEventListener("toggle", () => (det.open ? abertos.add(item) : abertos.delete(item)));
      det.addEventListener("input", atualizar);
      det.addEventListener("change", atualizar);
      return det;
    }));
  }
  const adicionar = el("button", { type: "button", class: "adicionar", onclick: () => {
    const novo = s.novo();
    abertos.add(novo);
    if (s.noInicio) arr.unshift(novo); else arr.push(novo);
    desenhar(); mudou();
    const det = itens.children[s.noInicio ? 0 : arr.length - 1];
    det.scrollIntoView({ block: "nearest" });
    det.querySelector(".corpo-item input, .corpo-item textarea, .corpo-item select")?.focus();
  } }, `+ ${s.adicionar}`);
  desenhar();
  return el("div", { class: "lista" }, s.noInicio ? adicionar : null, itens, s.noInicio ? null : adicionar);
}

function secao(s) {
  const contador = el("span", { class: "conta-itens" });
  const corpo = el("div", { class: "secao-corpo" });
  if (s.ajuda) corpo.append(el("p", { class: "ajuda topo-secao" }, s.ajuda));
  if (s.lista) corpo.append(listaItens(dados[s.lista], s, contador));
  else corpo.append(...s.campos.map((c) => campo(s.objeto ? dados[s.objeto] : dados, c)));
  return el("details", { class: "secao", open: !!s.aberta }, el("summary", {}, s.titulo, contador), corpo);
}

// ---------------- o que cada página tem ----------------
const LINK = [
  { chave: "rotulo", tipo: "linha", rotulo: "Texto do link", exemplo: "Texto do link (ex.: Código no GitHub)" },
  { chave: "url", tipo: "url", rotulo: "Endereço", exemplo: "https://…" },
];
const campoLinks = { chave: "links", tipo: "linhas", rotulo: "Links", item: LINK, novo: () => ({ rotulo: "", url: "" }),
  adicionar: "Adicionar link" };
const campoAutores = { chave: "autores", tipo: "linhas", rotulo: "Autores", colar: true, adicionar: "Adicionar autor",
  novo: () => ({ nome: "", membro: "" }),
  ajuda: "Nome como aparece na citação. Quem é da equipe sai em negrito, com o cartão da pessoa ao passar o mouse.",
  item: [{ chave: "nome", tipo: "linha", rotulo: "Nome na citação", exemplo: "Nome na citação (ex.: VIEIRA, L. C.)" },
    { chave: "membro", tipo: "escolha", rotulo: "Membro da equipe", opcoes: opcoesMembros("— autor externo —") }] };
const campoAnoDoi = { tipo: "par", campos: [{ chave: "ano", tipo: "numero", rotulo: "Ano" },
  { chave: "doi", tipo: "doi", rotulo: "DOI", exemplo: "10.xxxx/xxxxx (sem https://doi.org/)" }] };

const camposPessoa = (coordenador) => [
  coordenador ? { chave: "papel", tipo: "linha", rotulo: "Selo", ajuda: "Aparece acima do nome (ex.: Coordenador)." } : null,
  { chave: "nome", tipo: "linha", rotulo: "Nome", obrigatorio: true, aoSair: idMembro },
  { chave: "foto", tipo: "imagem", rotulo: "Foto", pasta: "equipe", formato: "foto", padrao: FOTO_PADRAO,
    base: (p) => p.id || slug(p.nome, "_") || "foto", ajuda: "Recortada em quadrado (360 × 360 px)." },
  { chave: "bio", tipo: "area", rotulo: "Descrição", linhas: 5 },
  { tipo: "par", campos: [{ chave: "lattes", tipo: "url", rotulo: "Lattes", exemplo: "http://lattes.cnpq.br/…" },
    { chave: "linkedin", tipo: "url", rotulo: "LinkedIn", exemplo: "https://www.linkedin.com/in/…" }] },
].filter(Boolean);

const camposTrabalho = (comFigura) => [
  { chave: "titulo", tipo: "area", linhas: 2, rotulo: "Título", obrigatorio: true, aoSair: idTrabalho },
  campoAutores,
  campoAnoDoi,
  { chave: "veiculo", tipo: "linha", rotulo: comFigura ? "Periódico (ou repositório do preprint)" : "Evento",
    exemplo: comFigura ? "Ex.: Transport in Porous Media, v. 152, 2025" : "Ex.: CILAMCE 2025, Foz do Iguaçu" },
  campoLinks,
  comFigura ? { chave: "figura", tipo: "imagem", rotulo: "Figura", pasta: "artigos", formato: "figura",
    base: (t) => t.id || "figura", ajuda: "Reduzida para até 1200 px de largura." } : null,
  comFigura ? { chave: "credito", tipo: "linha", rotulo: "Legenda da figura", formatacao: true,
    exemplo: "Ex.: Figura de Vieira et al. (2026)." } : null,
  { chave: "abstract", tipo: "area", linhas: 6, rotulo: "Abstract / resumo" },
  { chave: "idioma", tipo: "escolha", rotulo: "Título do quadro do resumo",
    opcoes: () => [["en", "Abstract (texto em inglês)"], ["pt", "Resumo (texto em português)"]] },
].filter(Boolean);

const camposResumo = [
  { chave: "titulo", tipo: "area", linhas: 2, rotulo: "Título", obrigatorio: true },
  campoAutores,
  campoAnoDoi,
  { chave: "evento", tipo: "linha", rotulo: "Evento", exemplo: "Ex.: InterPore 2025, Albuquerque (EUA)" },
];

const camposPostagem = [
  { chave: "titulo", tipo: "linha", rotulo: "Título", obrigatorio: true, aoSair: idPostagem },
  { tipo: "par", campos: [{ chave: "data", tipo: "data", rotulo: "Data", obrigatorio: true },
    { chave: "autor", tipo: "escolha", rotulo: "Autor", opcoes: opcoesMembros("— escolha —") }] },
  { chave: "tags", tipo: "etiquetas", rotulo: "Etiquetas", exemplo: "Ex.: Eventos, InterPore", ajuda: "Separadas por vírgula." },
  { chave: "imagem", tipo: "objeto", rotulo: "Imagem", opcional: true, adicionar: "Adicionar imagem",
    novo: () => ({ arquivo: "", largura: 0, altura: 0, alt: "", credito: "" }),
    campos: [
      { chave: "arquivo", tipo: "imagem", rotulo: "Arquivo", pasta: "newsletter", formato: "post",
        base: (o, ctx) => (ctx.item && ctx.item.id) || "imagem", dimensoes: (o, w, h) => { o.largura = w; o.altura = h; },
        ajuda: "Reduzida para até 1280 px de largura." },
      { chave: "alt", tipo: "linha", rotulo: "Descrição da imagem (para leitores de tela)" },
      { chave: "credito", tipo: "linha", rotulo: "Crédito", formatacao: true },
    ] },
  { chave: "paragrafos", tipo: "paragrafos", rotulo: "Texto", linhas: 8, formatacao: true },
  { chave: "prazos", tipo: "linhas", rotulo: "Datas importantes", adicionar: "Adicionar data", novo: () => ({ data: "", texto: "" }),
    item: [{ chave: "data", tipo: "linha", rotulo: "Data", exemplo: "Data (ex.: 11/01/2027)" },
      { chave: "texto", tipo: "linha", rotulo: "O quê", exemplo: "O quê (ex.: fim da submissão de resumos)" }] },
  campoLinks,
];

const tituloTrabalho = (t) => [t.ano, t.titulo].filter(Boolean).join(" · ");
const SECOES_GRUPO = [
  { titulo: "Descrição do grupo", aberta: true,
    campos: [{ chave: "descricao", tipo: "paragrafos", rotulo: "Texto de abertura da página do grupo", linhas: 6, formatacao: true }] },
  { titulo: "Áreas de atuação", lista: "expertise", adicionar: "Adicionar área", tituloItem: (x) => x.titulo,
    novo: () => ({ titulo: "", texto: "" }),
    item: [{ chave: "titulo", tipo: "linha", rotulo: "Título", obrigatorio: true },
      { chave: "texto", tipo: "area", linhas: 3, rotulo: "Texto", formatacao: true }] },
  { titulo: "Coordenação", objeto: "coordenador", campos: camposPessoa(true) },
  { titulo: "Equipe", lista: "equipe", adicionar: "Adicionar membro", tituloItem: (p) => p.nome, novo: pessoaVazia,
    item: camposPessoa(false), ajuda: "No site, a equipe aparece em ordem alfabética." },
  { titulo: "Artigos em periódicos", lista: "artigos", adicionar: "Adicionar artigo", noInicio: true, tituloItem: tituloTrabalho,
    novo: novoTrabalho(true), item: camposTrabalho(true), ajuda: "Aparecem na ordem desta lista (o mais recente primeiro)." },
  { titulo: "Artigos sob revisão de pares", lista: "revisao", adicionar: "Adicionar artigo", noInicio: true,
    tituloItem: tituloTrabalho, novo: novoTrabalho(true), item: camposTrabalho(true) },
  { titulo: "Trabalhos completos em congressos", lista: "completos", adicionar: "Adicionar trabalho", noInicio: true,
    tituloItem: tituloTrabalho, novo: novoTrabalho(false), item: camposTrabalho(false) },
  { titulo: "Resumos apresentados em congressos", lista: "resumos", adicionar: "Adicionar resumo", noInicio: true,
    tituloItem: tituloTrabalho, item: camposResumo,
    novo: () => ({ ano: new Date().getFullYear(), autores: [], titulo: "", evento: "", doi: "" }) },
  { titulo: "Newsletter", lista: "postagens", adicionar: "Nova postagem", noInicio: true,
    tituloItem: (p) => [p.data, p.titulo].filter(Boolean).join(" · "), item: camposPostagem,
    novo: () => ({ id: "", data: hoje(), autor: "", tags: [], titulo: "", imagem: null, paragrafos: [], prazos: [], links: [] }),
    ajuda: "Postagens na ordem desta lista (a mais recente primeiro)." },
];

const SECOES_GERAL = [
  { titulo: "Sobre nós", aberta: true,
    campos: [{ chave: "sobre", tipo: "paragrafos", rotulo: "Texto da página Sobre nós", linhas: 10, formatacao: true }] },
  { titulo: "Grupos", lista: "grupos", adicionar: "Adicionar grupo", tituloItem: (g) => g.nome,
    novo: () => ({ id: "", nome: "", resumo: "" }),
    ajuda: "Nome e resumo de cada grupo (cartões da página Sobre nós e abas do site). Um grupo novo começa com a página "
      + "vazia: depois de salvar, edite-o pelos botões acima. A senha do admin de um grupo novo é criada com "
      + "gerador/admin_acessos.py.",
    item: [{ chave: "nome", tipo: "linha", rotulo: "Nome", obrigatorio: true, aoSair: idGrupo },
      { chave: "resumo", tipo: "area", linhas: 3, rotulo: "Resumo (cartão na página Sobre nós)", formatacao: true }] },
  { titulo: "Parceiros (rodapé de todas as páginas)", lista: "parceiros", adicionar: "Adicionar parceiro",
    tituloItem: (p) => [p.sigla, p.nome].filter(Boolean).join(" – "),
    novo: () => ({ sigla: "", nome: "", url: "", logo: "", largura: 0, altura: 0, alt: "", destaque: false }),
    ajuda: "Os parceiros em destaque ficam na primeira linha, com borda vermelha; os demais, na linha de baixo.",
    item: [
      { tipo: "par", campos: [{ chave: "sigla", tipo: "linha", rotulo: "Sigla", obrigatorio: true },
        { chave: "destaque", tipo: "marca", rotulo: "Em destaque (primeira linha)" }] },
      { chave: "nome", tipo: "linha", rotulo: "Nome completo" },
      { chave: "url", tipo: "url", rotulo: "Site", exemplo: "https://…" },
      { chave: "logo", tipo: "imagem", rotulo: "Logo", pasta: "parceiros", formato: "logo", base: (p) => slug(p.sigla) || "logo",
        dimensoes: (o, w, h) => { o.largura = w; o.altura = h; }, ajuda: "SVG ou PNG (reduzido para até 200 px de altura)." },
      { chave: "alt", tipo: "linha", rotulo: "Texto alternativo do logo", exemplo: "Ex.: Petrobras" },
    ] },
  { titulo: "LinkedIn (rodapé)", lista: "linkedin", adicionar: "Adicionar página", tituloItem: (l) => l.rotulo || l.url,
    novo: () => ({ rotulo: "", url: "" }),
    item: [{ chave: "rotulo", tipo: "linha", rotulo: "Nome", obrigatorio: true },
      { chave: "url", tipo: "url", rotulo: "Endereço", exemplo: "https://www.linkedin.com/company/…" }] },
  { titulo: "Site e login", campos: [
    { chave: "titulo", tipo: "linha", rotulo: "Título do site" },
    { chave: "descricao", tipo: "area", linhas: 2, rotulo: "Descrição (para buscadores)" },
    { chave: "login_dados", tipo: "url", rotulo: "Endereço do cartão “Dados Rocha Digital” na página de login" },
  ] },
];

function desenhar() {
  seq = 0;
  abertos = new WeakSet();
  const nav = $("#alvos");
  nav.hidden = papel !== "geral";
  if (papel === "geral") {
    const alvos = [["geral", "Sobre nós e grupos"], ...(geral.grupos || []).filter((g) => g.id).map((g) => [g.id, g.nome || g.id])];
    nav.replaceChildren(...alvos.map(([id, rot]) => el("button", { type: "button", class: id === alvo ? "ativa" : null,
      onclick: () => { if (id !== alvo) abrirAlvo(id); } }, rot)));
  }
  const intro = $("#intro");
  intro.replaceChildren(alvo === "geral"
    ? "Página Sobre nós, grupos e rodapé (parceiros e LinkedIn, comuns a todas as páginas)."
    : el("span", {}, "Página do grupo ", el("strong", {}, nomeGrupo(alvo)), "."),
  " As alterações só vão para o site quando você clica em ", el("strong", {}, "Salvar e publicar"),
  "; o site é atualizado em 1–2 minutos.");
  $("#formulario").replaceChildren(...(alvo === "geral" ? SECOES_GERAL : SECOES_GRUPO).map(secao));
  $("#ver-site").href = alvo === "geral" ? "../index.html#sobre" : `../index.html#${alvo}/sobre`;
}

// ---------------- barra de salvar ----------------
function atualizarBarra() {
  const s = sujo();
  $("#btn-salvar").disabled = !s || salvando;
  $("#btn-descartar").disabled = !s || salvando;
  if (salvando) return;
  const e = $("#estado");
  e.textContent = s ? "Alterações não salvas." : "Sem alterações.";
  e.className = s ? "sujo" : "";
}
function estado(textoEstado, classe = "") {
  const e = $("#estado");
  e.textContent = textoEstado;
  e.className = classe;
}
function publicacao(textoPub, classe = "") {
  const p = $("#publicacao");
  p.textContent = textoPub;
  p.className = classe;
}

async function lerPublicado() {
  try {
    const r = await fetch(`../publicado.json?t=${Date.now()}`, { cache: "no-store" });
    return r.ok ? await r.json() : null;
  } catch (e) {
    return null;
  }
}
async function acompanharPublicacao(commit, antes) {
  const meu = ++acompanhamento;
  const fim = Date.now() + 8 * 60e3;
  publicacao("Publicando o site… (o GitHub leva 1–2 minutos)");
  let ultimo = antes;
  while (Date.now() < fim) {
    await espera(6000);
    if (meu !== acompanhamento) return;
    const p = await lerPublicado();
    if (!p || !p.commit || p.commit === ultimo) continue;
    ultimo = p.commit;
    if (await Repositorio.inclui(p.commit, commit)) {
      if (meu === acompanhamento) publicacao("Site atualizado ✓", "ok");
      return;
    }
  }
  if (meu === acompanhamento) publicacao("Salvo, mas o site ainda não foi atualizado. Veja a aba Actions do repositório no GitHub.", "aviso");
}

async function salvar() {
  if (salvando || !sujo()) return;
  completarIds();
  const faltam = incompletos();
  if (faltam && !confirm(`${faltam === 1 ? "Um item está" : `${faltam} itens estão`} sem nome ou título e não vai`
    + `${faltam === 1 ? "" : "o"} aparecer no site. Salvar assim mesmo?`)) return;
  salvando = true;
  $("#btn-salvar").disabled = $("#btn-descartar").disabled = true;
  $("#btn-recarregar").hidden = true;
  estado("Salvando…");
  const caminho = `conteudo/${alvo}.json`;
  const usadas = imagensUsadas();
  const arquivos = [{ caminho, texto: JSON.stringify(dados, null, 2) + "\n" }];
  for (const [c, im] of pendentes) if (usadas.has(c)) arquivos.push({ caminho: c, b64: im.b64, sha: im.sha });
  for (const c of refsLidas) if (!usadas.has(c)) arquivos.push({ caminho: c, apagar: true });   // imagem trocada ou tirada
  if (alvo === "geral") {   // grupo novo: começa com a página vazia
    for (const g of dados.grupos) {
      if (g.id) arquivos.push({ caminho: `conteudo/${g.id}.json`, texto: JSON.stringify(esqueletoGrupo(), null, 2) + "\n", novo: true });
    }
  }
  const nomePapel = (acessos.papeis[papel] && acessos.papeis[papel].nome) || papel;
  const mensagem = `Editor (${nomePapel}): ${nomeAlvo(alvo)}`;
  const antes = await lerPublicado();
  try {
    const commit = await Repositorio.gravar(arquivos, mensagem, (atual) => {
      if ((atual.arquivos.get(caminho) || null) !== (lido.sha || null)) throw Object.assign(new Error("conflito"), { conflito: true });
    });
    for (const a of arquivos) if (a.b64 && pendentes.has(a.caminho)) pendentes.get(a.caminho).sha = a.sha;
    original = JSON.stringify(dados);
    refsLidas = usadas;
    for (const c of [...pendentes.keys()]) if (usadas.has(c)) pendentes.delete(c);
    if (alvo === "geral") geral = JSON.parse(original);
    try {
      lido = await Repositorio.estado();
      lido.sha = lido.arquivos.get(caminho) || null;
    } catch (e) { /* a próxima gravação lê de novo */ }
    salvando = false;
    atualizarBarra();
    estado(`Salvo às ${new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}.`);
    if (alvo === "geral") desenhar();   // nomes dos grupos nos botões
    acompanharPublicacao(commit, antes && antes.commit);
  } catch (e) {
    salvando = false;
    atualizarBarra();
    if (e.conflito) {
      estado("Não salvo: outra pessoa salvou esta página depois que você a abriu. Copie o que precisar (suas alterações "
        + "continuam na tela) e clique em Recarregar.", "erro");
      $("#btn-recarregar").hidden = false;
    } else {
      estado(`Não salvo. ${mensagemErro(e)}`, "erro");
    }
  }
}

// ---------------- telas ----------------
function msgLogin(t, erro = false) {
  const m = $("#login-msg");
  m.hidden = !t;
  m.textContent = t || "";
  m.className = `msg${erro ? " erro" : ""}`;
}

async function abrirAlvo(a, { forcar = false } = {}) {
  if (!forcar && sujo() && !confirm("Há alterações não salvas nesta página. Descartar?")) return;
  estado("Carregando…");
  try {
    lido = await Repositorio.estado();
    const caminho = `conteudo/${a}.json`;
    const sha = lido.arquivos.get(caminho) || null;
    const d = sha ? JSON.parse(texto(await Repositorio.ler(sha))) : {};
    lido.sha = sha;
    if (a === "geral") geral = JSON.parse(JSON.stringify(d));
    alvo = a;
    dados = normalizar(a, d);
    original = JSON.stringify(dados);
    refsLidas = imagensUsadas();
    pendentes.clear();
    $("#btn-recarregar").hidden = true;
    desenhar();
    atualizarBarra();
    window.scrollTo(0, 0);
  } catch (e) {
    estado(`Não foi possível carregar. ${mensagemErro(e)}`, "erro");
  }
}

async function entrar(e) {
  e.preventDefault();
  const usuario = $("#login-usuario").value.trim().toLowerCase();
  const campoSenha = $("#login-senha");
  const senha = campoSenha.value.trim();
  if (!usuario || !senha) return;
  $("#login-entrar").disabled = true;
  msgLogin("Conferindo usuário e senha…");
  // o acesso (admin geral ou grupo) é o do usuário; nada vem pré-escolhido
  const h = await hashUsuario(usuario);
  const p = Object.keys(acessos.papeis).find((id) => acessos.papeis[id].usuario === h);
  try {
    if (!p) throw new Error("usuário desconhecido");
    token = await abrirToken(acessos.papeis[p], usuario, senha, p);
  } catch (err) {
    token = null;
    msgLogin("Usuário ou senha incorretos.", true);
    $("#login-entrar").disabled = false;
    campoSenha.select();
    return;
  }
  campoSenha.value = "";
  papel = p;
  msgLogin("Carregando o conteúdo…");
  try {
    lido = await Repositorio.estado();
    const sha = lido.arquivos.get("conteudo/geral.json");
    geral = sha ? JSON.parse(texto(await Repositorio.ler(sha))) : { grupos: [] };
  } catch (err) {
    token = null;
    msgLogin(mensagemErro(err), true);
    $("#login-entrar").disabled = false;
    return;
  }
  if (papel !== "geral" && !(geral.grupos || []).some((g) => g.id === papel)) {
    token = null;
    msgLogin("Este grupo não está mais no site (confira com o admin geral).", true);
    $("#login-entrar").disabled = false;
    return;
  }
  $("#tela-login").hidden = true;
  $("#tela-editor").hidden = false;
  $("#barra").hidden = false;
  $("#conta").hidden = false;
  $("#conta-nome").textContent = (acessos.papeis[papel] && acessos.papeis[papel].nome) || papel;
  await abrirAlvo(papel, { forcar: true });
}

async function iniciar() {
  $("#form-login").addEventListener("submit", entrar);
  $("#btn-salvar").addEventListener("click", salvar);
  $("#btn-descartar").addEventListener("click", () => {
    if (!confirm("Descartar as alterações não salvas?")) return;
    dados = JSON.parse(original);
    pendentes.clear();
    desenhar();
    atualizarBarra();
  });
  $("#btn-recarregar").addEventListener("click", () => {
    if (confirm("Recarregar a página do repositório? As alterações não salvas serão perdidas.")) abrirAlvo(alvo, { forcar: true });
  });
  $("#btn-sair").addEventListener("click", () => {
    if (sujo() && !confirm("Há alterações não salvas. Sair assim mesmo?")) return;
    token = null;
    dados = null;
    location.reload();
  });
  addEventListener("beforeunload", (e) => { if (sujo()) { e.preventDefault(); e.returnValue = ""; } });
  addEventListener("keydown", (e) => {   // Ctrl+S salva
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s" && dados) { e.preventDefault(); salvar(); }
  });

  if (!DONO || !REPO) { msgLogin("Editor sem repositório configurado (admin/config.js).", true); $("#login-entrar").disabled = true; return; }
  if (!window.crypto || !crypto.subtle) {
    msgLogin("Abra o editor pelo endereço do site (https://…); assim o navegador permite o login.", true);
    $("#login-entrar").disabled = true;
    return;
  }
  try {
    const r = await fetch(`acessos.json?t=${Date.now()}`, { cache: "no-store" });
    if (!r.ok) throw new Error(String(r.status));
    acessos = await r.json();
    if (!acessos.papeis || !Object.keys(acessos.papeis).length) throw new Error("vazio");
  } catch (e) {
    msgLogin("O editor ainda não foi configurado: falta o arquivo admin/acessos.json (ver o README do repositório).", true);
    $("#login-entrar").disabled = true;
    return;
  }
  const pedido = PARAMS.get("papel");   // só para avisar quando o grupo ainda não tem usuário
  if (pedido && pedido !== "geral" && !acessos.papeis[pedido]) msgLogin("Este grupo ainda não tem usuário e senha. Entre com o Admin geral.", true);
  $("#login-usuario").focus();
}

iniciar();
