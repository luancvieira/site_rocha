"""Gera o site IA-LAMCE (HTML estático) a partir do conteúdo em conteudo/ (JSON) e imagens/, e confere o conteúdo.

Uso, na raiz do repositório:
  python gerador/site_gerar.py               gera o site em _site/ (abra _site/index.html com duplo clique)
  python gerador/site_gerar.py --verificar   só confere o conteúdo (JSON, campos, datas, links, imagens); não grava nada
  python gerador/site_gerar.py --servir      gera e abre o site no navegador (http://localhost:8000); Ctrl+C para parar
O README explica como atualizar o conteúdo. No GitHub, o workflow .github/workflows/publicar.yml faz a mesma
conferência a cada push e, no ramo main, gera e publica o site no GitHub Pages.

Onde fica cada coisa (no repositório)
  conteudo/geral.json          título, Sobre nós, grupos (nome e resumo do cartão), parceiros e LinkedIn do rodapé
  conteudo/<grupo>.json        página de cada grupo: descrição, áreas de atuação (chave expertise), equipe, produção e newsletter
  imagens/<grupo>/             equipe/ (fotos), artigos/ (figuras) e newsletter/ (imagens das postagens)
  imagens/comum/               parceiros/ (logos) e modelo/ (foto padrão de quem ainda não tem foto)
  gerador/site_gerar.py        este arquivo: monta as páginas, o menu e o estilo, e confere o conteúdo

O que sai (na pasta de saída)
  index.html                   menu: Sobre nós e uma aba por grupo (sub-abas Sobre o grupo, Equipe e Newsletter);
                               à direita, o botão Login, que abre login/index.html
  login/index.html             o cartão Dados Rocha Digital
  login/login.js               só no site completo: o login dos dados, num arquivo à parte (ver escrever_login)
  sobre/index.html             Sobre nós (geral), com os cartões dos grupos
  <grupo>/index.html, equipe.html e newsletter.html
  comum/style.css e comum/img/ estilo e imagens comuns; <grupo>/img/ imagens do grupo

Textos: nos campos de texto corrido (descrição, Sobre nós, áreas de atuação, parágrafos e créditos), **negrito**,
*itálico* e [texto](https://link) viram HTML. Nomes, títulos, bios e abstracts saem como estão.
O site gerado é estático: abre com duplo clique em index.html, sem Python.

O site completo do grupo Rocha Digital (com as abas restritas e o login delas) é gerado fora do repositório,
chamando gerar() com o parâmetro completo (ver site_gerar.py na pasta registro do projeto). O login dele fica num
arquivo à parte, login/login.js, que pode ser trocado pelo login de um servidor sem mexer no resto.
"""
import argparse
import hashlib
import html
import json
import re
import shutil
import struct
import sys
import tempfile
import unicodedata
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
# páginas de cada grupo: chave -> (arquivo, rótulo da sub-aba)
PAGINAS = {"sobre": ("index.html", "Sobre o grupo"), "equipe": ("equipe.html", "Equipe"),
           "newsletter": ("newsletter.html", "Newsletter")}
FOTO_PADRAO = "../comum/img/modelo/pessoa.svg"   # membro sem foto
EM_DESENVOLVIMENTO = "Em desenvolvimento."         # mensagem das partes ainda sem conteúdo
RESERVADOS = {"sobre", "login", "admin", "comum", "img", "index", "geral"}   # não podem ser id de grupo
esc = html.escape


# ---------------- leitura do conteúdo ----------------
def slug(texto):
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")


def pid(p):
    """id do membro (usado nas citações e no autor das postagens): o campo id ou, sem ele, o nome."""
    return p.get("id") or slug(p.get("nome", ""))


class Grupo:
    """Um grupo: id, nome e resumo vêm de geral.json; o resto, de conteudo/<id>.json (o que faltar fica vazio)."""

    def __init__(self, info, dados):
        self.id, self.nome, self.resumo = info["id"], info.get("nome") or info["id"], info.get("resumo", "")
        self.descricao = dados.get("descricao", "")
        self.expertise = [x for x in dados.get("expertise", []) if x.get("titulo")]
        c = dados.get("coordenador") or {}
        self.coordenador = c if c.get("nome") else None
        self.equipe = [p for p in dados.get("equipe", []) if p.get("nome")]
        self.artigos = [a for a in dados.get("artigos", []) if a.get("titulo")]
        self.revisao = [a for a in dados.get("revisao", []) if a.get("titulo")]
        self.completos = [a for a in dados.get("completos", []) if a.get("titulo")]
        self.resumos = [r for r in dados.get("resumos", []) if r.get("titulo")]
        self.postagens = [p for p in dados.get("postagens", []) if p.get("titulo")]
        self.links_extra = {}   # links só do site completo, por id do trabalho

    def pessoas(self):
        return ([self.coordenador] if self.coordenador else []) + self.equipe

    def membro(self, mid):
        return next((p for p in self.pessoas() if pid(p) == mid), None) if mid else None


def ler_json(caminho):
    with open(caminho, encoding="utf-8-sig") as f:   # utf-8-sig: aceita também arquivo salvo com BOM
        return json.load(f)


def carregar(conteudo):
    geral = ler_json(conteudo / "geral.json")
    grupos, vistos = [], set()
    for info in geral.get("grupos", []):
        gid = info.get("id", "")
        if not re.fullmatch(r"[a-z0-9_]+", gid) or gid in RESERVADOS or gid in vistos:
            print(f"  AVISO: grupo ignorado, id inválido ou repetido: {gid!r}")
            continue
        vistos.add(gid)
        arq = conteudo / f"{gid}.json"
        grupos.append(Grupo(info, ler_json(arq) if arq.exists() else {}))
    return geral, grupos


# ---------------- texto ----------------
def formatar(texto):
    """Texto -> HTML: escapa e transforma **negrito**, *itálico* e [texto](https://link)."""
    t = esc(texto or "")
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])", r"<em>\1</em>", t)
    return t


def paragrafos(textos, classe="lead"):
    if isinstance(textos, str):
        textos = [textos]
    return "".join(f'<p class="{classe}">{formatar(t)}</p>' for t in textos if t and t.strip())


def ordem_alfabetica(p):
    """Ordem alfabética pelo nome como aparece no site, sem acentos (Júlio fica entre Carlos e Lizianne)."""
    return unicodedata.normalize("NFKD", p["nome"]).encode("ascii", "ignore").decode().lower()


def dimensoes(caminho):
    """(largura, altura) da imagem, lida do cabeçalho do arquivo (PNG, JPEG, GIF, WebP ou SVG), sem bibliotecas externas.
    O navegador reserva o espaço antes de carregar, e o link direto para uma seção não desloca."""
    try:
        d = Path(caminho).read_bytes()
    except OSError:
        return None
    try:
        if d[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", d[16:24])
        if d[:6] in (b"GIF87a", b"GIF89a"):
            return struct.unpack("<HH", d[6:10])
        if d[:4] == b"RIFF" and d[8:12] == b"WEBP":
            tipo = d[12:16]
            if tipo == b"VP8 ":
                w, h = struct.unpack("<HH", d[26:30])
                return w & 0x3FFF, h & 0x3FFF
            if tipo == b"VP8L":
                b = int.from_bytes(d[21:25], "little")
                return (b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1
            if tipo == b"VP8X":
                return int.from_bytes(d[24:27], "little") + 1, int.from_bytes(d[27:30], "little") + 1
            return None
        if d[:2] == b"\xff\xd8":   # JPEG: procura o marcador SOF (início do quadro), que traz altura e largura
            i = 2
            while i + 9 < len(d):
                if d[i] != 0xFF:
                    i += 1
                    continue
                m = d[i + 1]
                if m == 0xFF:
                    i += 1
                elif m in (0x01, 0xD8) or 0xD0 <= m <= 0xD7:
                    i += 2
                elif 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", d[i + 5:i + 9])
                    return w, h
                else:
                    i += 2 + struct.unpack(">H", d[i + 2:i + 4])[0]
            return None
        tag = re.search(r"<svg\b[^>]*>", d[:8192].decode("utf-8", "ignore"))
        if tag:
            w = re.search(r'\swidth="([\d.]+)(?:px)?"', tag.group(0))
            h = re.search(r'\sheight="([\d.]+)(?:px)?"', tag.group(0))
            if w and h:
                return round(float(w.group(1))), round(float(h.group(1)))
            vb = re.search(r'\sviewBox="[\d.-]+[ ,]+[\d.-]+[ ,]+([\d.]+)[ ,]+([\d.]+)"', tag.group(0))
            if vb:
                return round(float(vb.group(1))), round(float(vb.group(2)))
    except (struct.error, ValueError, IndexError):
        pass
    return None


def img(valor, pasta):
    """Nome de arquivo -> img/<pasta>/<nome>. Com "/" no valor, o caminho vale como está (relativo à pasta do grupo)."""
    return valor if "/" in valor else f"img/{pasta}/{valor}"


def foto(p):
    return img(p["foto"], "equipe") if p.get("foto") else FOTO_PADRAO


# ---------------- pedaços das páginas ----------------
ICO_LATTES = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 2h9l5 5v15H6z" fill="none" stroke="currentColor" '
              'stroke-width="2" stroke-linejoin="round"/><path d="M9 12h8M9 16h8M9 8h4" stroke="currentColor" stroke-width="2"/></svg>')
ICO_LINKEDIN = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M4.98 3.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM3 '
                '9.75h4V21H3zM9.75 9.75h3.8v1.54h.06c.53-1 1.83-2.05 3.77-2.05 4.03 0 4.77 2.65 4.77 6.1V21h-4v-5.02c0-1.2-.02-2.74-1.67-2.74'
                '-1.67 0-1.93 1.3-1.93 2.65V21h-4z"/></svg>')
ICO_GITHUB = ('<svg viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 '
              '6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15'
              '-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87'
              '.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82'
              ' 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01'
              ' 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>')
ICO_PESSOA = ('<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="4" fill="none" stroke="currentColor" '
              'stroke-width="2"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7" fill="none" stroke="currentColor" '
              'stroke-width="2" stroke-linecap="round"/></svg>')
ICO_LUA = ('<svg class="ico-lua" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" '
           'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>')
ICO_SOL = ('<svg class="ico-sol" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" '
           'stroke-width="1.8"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6'
           'M17.1 6.9l1.6-1.6" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>')
BOTAO_TEMA = ('<button id="btn-tema" class="tema" type="button" aria-label="Modo escuro" aria-pressed="false" '
              f'title="Mudar para o modo escuro">{ICO_LUA}{ICO_SOL}</button>')
ICO_SAIR = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h5v16h-5M10 8l-4 4 4 4M6 12h9" fill="none" '
            'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def pill(rot, url, alvo="_blank"):
    """Link em formato de pílula; links do GitHub ganham o ícone."""
    ico = ICO_GITHUB if "github." in url else ""
    rel = ' rel="noopener"' if alvo == "_blank" else ""
    return f'<a class="pill" href="{esc(url)}" target="{esc(alvo)}"{rel}>{ico}{esc(rot)}</a>'


def link_aba(rot, aba, pagina=None, classe="pill"):
    """Link para outra aba do site: dentro do site, troca a aba sem recarregar; fora dele, abre o index.html."""
    destino = aba + (f"/{pagina}" if pagina else "")
    href = f"../index.html?aba={aba}" + (f"&pagina={pagina}" if pagina else "")
    return f'<a class="{classe}" href="{esc(href)}" target="_top" data-ir="{esc(destino)}">{esc(rot)}</a>'


def info_card(titulo, texto):
    return f'<article class="info-card"><h4>{esc(titulo)}</h4><p>{formatar(texto)}</p></article>'


def autores_html(g, autores, sep=", "):
    """Autores; os da equipe (campo membro) em negrito e com o cartão da pessoa ao passar o mouse (ou tocar)."""
    partes = []
    for a in autores:
        m = g.membro(a.get("membro"))
        partes.append(f'<strong class="autor-equipe" tabindex="0" data-p="{esc(pid(m))}">{esc(a["nome"])}</strong>'
                      if m else esc(a["nome"]))
    return sep.join(partes)


def links_pessoa(p):
    out = []
    if p.get("lattes"):
        out.append(f'<a class="pill" href="{esc(p["lattes"])}" target="_blank" rel="noopener">{ICO_LATTES}Lattes</a>')
    if p.get("linkedin"):
        out.append(f'<a class="pill" href="{esc(p["linkedin"])}" target="_blank" rel="noopener">{ICO_LINKEDIN}LinkedIn</a>')
    return f'<div class="links">{"".join(out)}</div>' if out else ""


def card_pessoa(p):
    return f'''<article class="pessoa" id="p-{esc(pid(p))}">
  <div class="topo"><img class="foto" src="{esc(foto(p))}" alt="Foto de {esc(p["nome"])}" width="88" height="88">
    <h3>{esc(p["nome"])}</h3></div>
  <p class="bio">{esc(p.get("bio", ""))}</p>
  {links_pessoa(p)}
</article>'''


def card_trabalho(g, a, saida):
    itens = [l for l in a.get("links", []) + g.links_extra.get(a.get("id"), []) if l.get("url")]
    doi = (a.get("doi") or "").strip()
    links = ([pill(f"DOI {doi}", f"https://doi.org/{doi}")] if doi else []) + [
        pill(l.get("rotulo") or l["url"], l["url"], l.get("alvo") or "_blank") for l in itens]
    url_titulo = f"https://doi.org/{doi}" if doi else (itens[0]["url"] if itens else None)
    titulo = (f'<a href="{esc(url_titulo)}" target="_blank" rel="noopener">{esc(a["titulo"])}</a>' if url_titulo
              else esc(a["titulo"]))
    if a.get("figura"):
        src = img(a["figura"], "artigos")
        wh = dimensoes(saida / g.id / src)
        tam = f' width="{wh[0]}" height="{wh[1]}"' if wh else ""
        figura = (f'<figure class="fig"><a href="{esc(src)}" target="_blank"><img src="{esc(src)}"{tam} '
                  f'alt="Figura de exemplo: {esc(a["titulo"])}"></a>'
                  f'<figcaption>{formatar(a.get("credito") or "")}</figcaption></figure>')
    else:
        figura = ""   # sem figura: o card usa a largura toda
    resumo = (a.get("abstract") or "").strip()
    if resumo:
        en = (a.get("idioma") or "en") == "en"
        lang = ' lang="en"' if en else ""
        texto = (f'<details class="resumo" open><summary>{"Abstract" if en else "Resumo"}</summary>'
                 f'<p{lang}>{esc(resumo)}</p></details>')
    else:
        texto = ""
    classe = "trabalho" if figura else "trabalho sem-fig"
    return f'''<article class="{classe}" id="{esc(a.get("id") or slug(a["titulo"]))}">
  {figura}
  <div class="corpo">
    <p class="meta"><span class="ano">{esc(str(a.get("ano", "")))}</span> {esc(a.get("veiculo", ""))}</p>
    <h3>{titulo}</h3>
    <p class="autores">{autores_html(g, a.get("autores", []))}</p>
    <div class="links">{"".join(links)}</div>
    {texto}
  </div>
</article>'''


def item_congresso(g, r):
    ano, autores = esc(str(r.get("ano", ""))), r.get("autores", [])
    doi = (r.get("doi") or "").strip()
    d = f' <a href="https://doi.org/{esc(doi)}" target="_blank" rel="noopener">DOI {esc(doi)}</a>' if doi else ""
    ponto = "" if autores and autores[-1]["nome"].endswith(".") else "."   # "EVSUKOFF, A. G." já termina em ponto
    return (f'<li><span class="ano">{ano}</span> <span>{autores_html(g, autores, "; ")}{ponto} {esc(r["titulo"])}. '
            f'<em>{esc(r.get("evento", ""))}</em>, {ano}.{d}</span></li>')


def post_html(g, p, saida):
    m = g.membro(p.get("autor"))
    if not m:
        print(f'  AVISO: {g.id}: o autor da postagem {p.get("titulo")!r} não está na equipe')
    im = p.get("imagem") or {}
    figura = ""
    if im.get("arquivo"):
        src = img(im["arquivo"], "newsletter")
        wh = (im["largura"], im["altura"]) if im.get("largura") and im.get("altura") else dimensoes(saida / g.id / src)
        tam = f' width="{wh[0]}" height="{wh[1]}"' if wh else ""
        figura = (f'<figure class="post-fig"><img src="{esc(src)}"{tam} '
                  f'alt="{esc(im.get("alt", ""))}"><figcaption>{formatar(im.get("credito", ""))}</figcaption></figure>')
    tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in p.get("tags", []) if t)
    corpo = "".join(f"<p>{formatar(par)}</p>" for par in p.get("paragrafos", []) if par and par.strip())
    prazos = ""
    if p.get("prazos"):
        itens = "".join(f'<dt>{esc(x.get("data", ""))}</dt><dd>{esc(x.get("texto", ""))}</dd>' for x in p["prazos"])
        prazos = f'<div class="prazos"><h4>Datas importantes</h4><dl>{itens}</dl></div>'
    links = "".join(pill(l.get("rotulo") or l["url"], l["url"]) for l in p.get("links", []) if l.get("url"))
    bloco_links = f'<div class="links">{links}</div>' if links else ""
    data = p.get("data", "")
    dma = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", data)
    quando = f'<time datetime="{dma.group(3)}-{dma.group(2)}-{dma.group(1)}">{esc(data)}</time>' if dma else f"<time>{esc(data)}</time>"
    autor = f'''<footer class="post-autor">
    <img class="foto" src="{esc(foto(m))}" alt="Foto de {esc(m["nome"])}" width="64" height="64">
    <div>
      <span class="rotulo">Autor</span>
      <strong>{esc(m["nome"])}</strong>
      <p class="bio">{esc(m.get("bio", ""))}</p>
      {links_pessoa(m)}
    </div>
  </footer>''' if m else ""
    return f'''<article class="post" id="{esc(p.get("id") or slug(p["titulo"]))}">
  <header class="post-topo">{quando}{tags}</header>
  <h3 class="post-titulo">{esc(p["titulo"])}</h3>
  {figura}
  <div class="post-corpo">{corpo}</div>
  {prazos}
  {bloco_links}
  {autor}
</article>'''


def rodape(geral):
    """Rodapé de todas as páginas: faixa na largura toda com os parceiros (logo e "nome completo – SIGLA") e o LinkedIn.
    Os parceiros em destaque ficam na primeira linha; os demais, na de baixo."""
    def cartao(p, principal):
        classe = ' class="principal"' if principal else ""
        logo = ""
        if p.get("logo"):
            tam = f' width="{p["largura"]}" height="{p["altura"]}"' if p.get("largura") and p.get("altura") else ""
            src = p["logo"] if "/" in p["logo"] else f'../comum/img/parceiros/{p["logo"]}'
            logo = f'<span class="logo"><img src="{esc(src)}" alt="{esc(p.get("alt", ""))}"{tam} loading="lazy"></span>'
        nome = f'<span class="nome">{esc(p.get("nome", ""))} – <strong>{esc(p.get("sigla", ""))}</strong></span>'
        if p.get("url"):
            return f'<li{classe}><a class="parceiro" href="{esc(p["url"])}" target="_blank" rel="noopener">{logo}{nome}</a></li>'
        return f'<li{classe}><div class="parceiro">{logo}{nome}</div></li>'
    parceiros = [p for p in geral.get("parceiros", []) if p.get("sigla") or p.get("nome")]
    linhas = [[p for p in parceiros if p.get("destaque")], [p for p in parceiros if not p.get("destaque")]]
    blocos = "\n    ".join('<ul class="parceiros">' + "".join(cartao(p, i == 0 and linhas[1] != linha) for p in linha) + "</ul>"
                           for i, linha in enumerate(linhas) if linha)
    redes = "".join(f'<a class="pill" href="{esc(l["url"])}" target="_blank" rel="noopener">{ICO_LINKEDIN}{esc(l["rotulo"])}</a>'
                    for l in geral.get("linkedin", []) if l.get("url"))
    partes = []
    if blocos:
        partes.append(f"<h2>Parceiros</h2>\n    {blocos}")
    if redes:
        partes.append(f'<h2 class="redes-titulo">Acompanhe no LinkedIn</h2>\n    <div class="redes">{redes}</div>')
    if not partes:
        return ""
    conteudo = "\n    ".join(partes)
    return f'''<footer class="rodape" id="parceiros">
  <div class="rodape-conteudo">
    {conteudo}
  </div>
</footer>'''


# ---------------- páginas ----------------
def vazio(tag="p"):
    return f'<{tag} class="vazio">{esc(EM_DESENVOLVIMENTO)}</{tag}>'


def pagina_geral(geral, grupos):
    """Sobre nós (geral): texto de abertura e um cartão por grupo."""
    cartoes = "".join(f'''
    <article class="grupo-card">
      <h3>{esc(g.nome)}</h3>
      <p>{formatar(g.resumo) if g.resumo.strip() else vazio("span")}</p>
      <div class="links">{link_aba("Conhecer o grupo", g.id, classe="pill primaria")}{link_aba("Equipe", g.id, "equipe")}{link_aba("Newsletter", g.id, "newsletter")}</div>
    </article>''' for g in grupos)
    return f'''<section id="sobre">
  <h2>Sobre nós</h2>
  {paragrafos(geral.get("sobre", []))}
</section>
<section id="grupos">
  <h3 class="grupo">Grupos de pesquisa</h3>
  <div class="grade-grupos">{cartoes}
  </div>
</section>'''


def pagina_grupo(g, saida):
    """Sobre o grupo: descrição, áreas de atuação e produção bibliográfica. Parte sem conteúdo mostra "Em desenvolvimento."
    Na produção, só aparecem os tipos que têm trabalhos."""
    producao = []
    if g.artigos:
        producao.append('<h3 class="grupo">Artigos em periódicos</h3>' + "".join(card_trabalho(g, a, saida) for a in g.artigos))
    if g.revisao:
        producao.append('<h3 class="grupo">Artigos sob revisão de pares</h3>'
                        + "".join(card_trabalho(g, a, saida) for a in g.revisao))
    if g.completos or g.resumos:
        bloco = '<h3 class="grupo">Trabalhos em congressos</h3>'
        if g.completos:
            rot = "Trabalho completo" if len(g.completos) == 1 else "Trabalhos completos"
            bloco += f'<h4 class="subgrupo">{rot}</h4>' + "".join(card_trabalho(g, a, saida) for a in g.completos)
        if g.resumos:
            bloco += ('<h4 class="subgrupo">Resumos apresentados</h4><ul class="congressos">'
                      + "".join(item_congresso(g, r) for r in g.resumos) + "</ul>")
        producao.append(bloco)
    nav = ('<nav class="sub" aria-label="Seções"><a href="#atuacao">Áreas de atuação</a>'
           '<a href="#producao">Produção bibliográfica</a></nav>')
    cartoes = "".join(info_card(x["titulo"], x.get("texto", "")) for x in g.expertise)
    atuacao = f'''<section id="atuacao">
  <h3 class="grupo">Áreas de atuação</h3>
  {f'<div class="grade-info">{cartoes}</div>' if cartoes else vazio()}
</section>'''
    prod = f'''<section id="producao">
  <h2>Produção bibliográfica</h2>
  {"".join(producao) or vazio()}
</section>'''
    descricao = paragrafos(g.descricao) or vazio()
    return f'''{nav}
<section id="sobre">
  <h2>{esc(g.nome)}</h2>
  {descricao}
</section>
{atuacao}
{prod}'''


def pagina_equipe(g):
    c = g.coordenador
    coord = f'''<article class="pessoa coord" id="p-{esc(pid(c))}">
  <img class="foto" src="{esc(foto(c))}" alt="Foto de {esc(c["nome"])}" width="150" height="150">
  <div>
    <span class="selo">{esc(c.get("papel") or "Coordenador")}</span>
    <h3>{esc(c["nome"])}</h3>
    <p class="bio">{esc(c.get("bio", ""))}</p>
    {links_pessoa(c)}
  </div>
</article>''' if c else ""
    membros = "".join(card_pessoa(p) for p in sorted(g.equipe, key=ordem_alfabetica))
    sem_ninguem = "" if (c or membros) else vazio()
    return f'''<section id="equipe">
  <h2>Equipe</h2>
  {coord}{sem_ninguem}
  <div class="grade-equipe">
    {membros}
  </div>
</section>'''


def pagina_newsletter(g, saida):
    posts = "".join(post_html(g, p, saida) for p in g.postagens) or vazio()
    return f'''<div class="feed">
  <h2><em>Newsletter</em></h2>
  {posts}
</div>'''


def pagina_login(geral, completo):
    """Login: o cartão Dados Rocha Digital leva ao endereço login_dados de geral.json (a plataforma do LAMCE), nas duas
    versões. Sem esse endereço, no site completo, o cartão abre o login das abas restritas (login/login.js); essas abas
    continuam abrindo pelos links diretos (?aba=<aba> ou ?login=dados), que pedem o login."""
    url = (geral.get("login_dados") or "").strip()
    if completo and not url:
        dados = '<a class="login-card dados" href="../index.html?login=dados" target="_top" data-login="dados">'
    else:
        dados = f'<a class="login-card dados" href="{esc(url or "#")}" target="_top">'
    return f'''<section id="login">
  <h2>Login</h2>
  <div class="grade-login">
    {dados}<span class="rotulo">Dados</span><h3>Dados Rocha Digital</h3><p>Acesso aos dados do grupo Rocha Digital.</p></a>
  </div>
</section>'''


def cartao_autor(g):
    """Dados da equipe para o cartão que aparece sobre o nome dos autores (a Equipe é outra página)."""
    dados = {pid(p): {"nome": p["nome"], "foto": foto(p), "bio": p.get("bio", ""), "selo": p.get("papel")}
             for p in g.pessoas()}
    dados_js = json.dumps(dados, ensure_ascii=False).replace("</", "<\\/")
    return f'<div id="cartao-autor" role="tooltip" hidden></div>\n<script>\n  window.EQUIPE = {dados_js};\n{CARTAO_JS}</script>\n'


SCRIPT_PAGINA = """<script>
  // link direto (index.html?aba=...&secao=<id> na página principal): salta para a seção depois de carregar tudo,
  // sem restaurar a rolagem de visitas anteriores
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  window.addEventListener("load", () => {
    const alvo = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (!alvo) return;
    document.documentElement.style.scrollBehavior = "auto";   // salto direto, sem animar a página inteira
    alvo.scrollIntoView({ block: "start" });
    document.documentElement.style.scrollBehavior = "";
  });
  // links para outras abas (data-ir="grupo/página") e o login dos dados (data-login): dentro do site, a página
  // principal faz a troca sem recarregar
  document.addEventListener("click", (e) => {
    const a = e.target instanceof Element && e.target.closest("a[data-ir], a[data-login]");
    if (!a || window.parent === window) return;
    e.preventDefault();
    if (a.dataset.login) { window.parent.postMessage({ tipo: "ia-lamce-login-dados" }, "*"); return; }
    const [aba, pagina] = a.dataset.ir.split("/");
    window.parent.postMessage({ tipo: "ia-lamce-abrir", aba, pagina: pagina || null }, "*");
  });
</script>"""


def pagina(geral, titulo, corpo, css_v, scripts=""):
    return f'''<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(titulo)} · {esc(geral.get("titulo", "IA-LAMCE"))}</title>
<script>
{TEMA_PAGINA_JS}</script>
<link rel="stylesheet" href="../comum/style.css?v={css_v}">
</head>
<body>
<div class="wrap">
{corpo}
</div>
{rodape(geral)}
{scripts}{SCRIPT_PAGINA}
</body>
</html>
'''


# ---------------- modo claro / escuro ----------------
# As cores ficam em variáveis; o atributo data-tema="escuro" no <html> troca a paleta. A escolha fica guardada neste
# navegador (localStorage "ia-lamce-tema"); sem escolha, vale a do sistema. O botão fica na página principal, que
# avisa as páginas abertas nos iframes.
TEMA_CSS = """:root { color-scheme: light; --text: #262730; --muted: #6b6f7b; --line: #e3e5e9; --line-forte: #c9ccd3;
  --accent: #e34948; --accent-fundo: #e34948; --accent-fundo-hover: #c93d3c; --bg: #ffffff; --surface: #ffffff;
  --soft: #f6f7f9; --link: #1f5fbf; --erro: #c0392b; --rodape: #eef0f3; --rodape-linha: #dfe2e7; --coord-topo: #fff6f6;
  --linkedin: #0a66c2; --sublinhado: rgba(38, 39, 48, .45); --sombra: rgba(0, 0, 0, .08); --sombra-forte: rgba(0, 0, 0, .18); }
:root[data-tema="escuro"] { color-scheme: dark; --text: #e7e8ec; --muted: #a3a8b4; --line: #343844; --line-forte: #4b5160;
  --accent: #ff6b6a; --accent-fundo: #d8403f; --accent-fundo-hover: #ea5a59; --bg: #14161b; --surface: #1c1f26;
  --soft: #232731; --link: #8ab4ff; --erro: #ff8a80; --rodape: #0f1115; --rodape-linha: #2a2e38; --coord-topo: #2c1d21;
  --linkedin: #5aa2ea; --sublinhado: rgba(231, 232, 236, .45); --sombra: rgba(0, 0, 0, .4); --sombra-forte: rgba(0, 0, 0, .6); }
"""

TEMA_INICIO_JS = """  // modo claro/escuro antes de desenhar a página: a escolha guardada neste navegador ou a do sistema
  (function () {
    var t = null;
    try { t = localStorage.getItem("ia-lamce-tema"); } catch (e) { /* sem storage */ }
    if (t !== "escuro" && t !== "claro") t = window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "escuro" : "claro";
    document.documentElement.setAttribute("data-tema", t);
  })();
"""

TEMA_PAGINA_JS = """  // modo claro/escuro antes de desenhar: a escolha guardada, a da página principal (?tema=) ou a do sistema; depois,
  // a página principal avisa quando o modo muda
  (function () {
    var t = null, m = /[?&]tema=(escuro|claro)(&|$)/.exec(location.search);
    try { t = localStorage.getItem("ia-lamce-tema"); } catch (e) { /* sem storage */ }
    if (t !== "escuro" && t !== "claro")
      t = m ? m[1] : (window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "escuro" : "claro");
    document.documentElement.setAttribute("data-tema", t);
    addEventListener("message", function (e) {
      var d = e.data;
      if (e.source === window.parent && d && d.tipo === "ia-lamce-tema" && (d.tema === "escuro" || d.tema === "claro"))
        document.documentElement.setAttribute("data-tema", d.tema);
    });
  })();
"""

TEMA_SHELL_JS = """  // Modo claro/escuro: o botão alterna e guarda a escolha neste navegador; sem escolha, acompanha o sistema. As páginas
  // do site nos iframes recebem o modo pelo endereço (?tema=) e, depois, por mensagem (as abas restritas não mudam).
  const btnTema = document.getElementById("btn-tema");
  function temaGuardado() {
    try { const t = localStorage.getItem("ia-lamce-tema"); return t === "escuro" || t === "claro" ? t : null; } catch (e) { return null; }
  }
  function temaAtual() { return document.documentElement.getAttribute("data-tema") === "escuro" ? "escuro" : "claro"; }
  function enviarTema(f) {
    if (f.id.slice(2) in RESTRITAS) return;
    try { f.contentWindow.postMessage({ tipo: "ia-lamce-tema", tema: temaAtual() }, "*"); } catch (e) { /* ainda sem página */ }
  }
  function aplicarTema(t) {
    document.documentElement.setAttribute("data-tema", t);
    btnTema.setAttribute("aria-pressed", String(t === "escuro"));
    btnTema.title = t === "escuro" ? "Mudar para o modo claro" : "Mudar para o modo escuro";
    document.querySelectorAll("main iframe").forEach(enviarTema);
  }
  btnTema.onclick = () => {
    const t = temaAtual() === "escuro" ? "claro" : "escuro";
    try { localStorage.setItem("ia-lamce-tema", t); } catch (e) { /* sem storage: vale enquanto a página estiver aberta */ }
    aplicarTema(t);
  };
  const temaSistema = window.matchMedia ? matchMedia("(prefers-color-scheme: dark)") : null;
  if (temaSistema && temaSistema.addEventListener)
    temaSistema.addEventListener("change", (e) => { if (!temaGuardado()) aplicarTema(e.matches ? "escuro" : "claro"); });
  aplicarTema(temaAtual());
"""


# ---------------- página principal (menu, iframes e login) ----------------
SHELL_CSS = """  html, body { margin: 0; height: 100%; font-family: "Source Sans 3", "Segoe UI", Roboto, Arial, sans-serif; color: var(--text);
    background: var(--bg); }
  body { display: flex; flex-direction: column; height: 100vh; height: 100dvh; }
  header { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; grid-template-areas: "titulo abas conta";
    align-items: end; column-gap: 22px; padding: 10px 22px 0; border-bottom: 1px solid var(--line); background: var(--bg); flex: none; }
  header h1 { grid-area: titulo; font-size: 1.15rem; margin: 0 8px 10px 0; font-weight: 700; white-space: nowrap; }
  header h1 a { color: inherit; text-decoration: none; }
  nav.abas { grid-area: abas; display: flex; gap: 4px; overflow-x: auto; scrollbar-width: none; -webkit-overflow-scrolling: touch; }
  nav.abas::-webkit-scrollbar { display: none; }
  nav.abas button { flex: none; border: none; background: none; font: inherit; font-size: 1rem; padding: 8px 14px 10px;
    cursor: pointer; color: var(--text); border-bottom: 3px solid transparent; white-space: nowrap; }
  nav.abas button:hover { color: var(--accent); }
  nav.abas button.ativa { color: var(--accent); border-bottom-color: var(--accent); }
  /* sub-abas do grupo aberto: Sobre o grupo, Equipe e Newsletter */
  nav.subabas { flex: none; display: flex; gap: 8px; padding: 8px 22px; background: var(--soft); border-bottom: 1px solid var(--line);
    overflow-x: auto; scrollbar-width: none; }
  nav.subabas::-webkit-scrollbar { display: none; }
  nav.subabas[hidden] { display: none; }
  nav.subabas button { flex: none; font: inherit; font-size: .92rem; padding: 4px 14px; border: 1px solid var(--line);
    border-radius: 999px; background: var(--surface); color: var(--text); cursor: pointer; white-space: nowrap; }
  nav.subabas button:hover { border-color: var(--accent); color: var(--accent); }
  nav.subabas button.ativa { background: var(--accent-fundo); border-color: var(--accent-fundo); color: #fff; }
  .conta { grid-area: conta; align-self: center; padding-bottom: 4px; display: flex; align-items: center; gap: 8px; }
  .conta a, .conta button { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--line); border-radius: 999px;
    background: var(--surface); color: var(--text); font: inherit; font-size: .95rem; padding: 6px 14px; cursor: pointer;
    text-decoration: none; white-space: nowrap; }
  .conta a:hover, .conta button:hover { border-color: var(--accent); color: var(--accent); }
  .conta button[hidden] { display: none; }
  .conta button.ativa { border-color: var(--accent); color: var(--accent); }
  .conta svg { width: 16px; height: 16px; }
  .conta button.tema { padding: 6px 9px; }
  .tema .ico-sol, [data-tema="escuro"] .tema .ico-lua { display: none; }
  [data-tema="escuro"] .tema .ico-sol { display: block; }
  main { flex: 1; position: relative; min-height: 0; }
  /* páginas inativas ficam invisíveis mas com o tamanho da janela, para os gráficos acompanharem o redimensionamento */
  main iframe { position: absolute; inset: 0; width: 100%; height: 100%; border: 0; visibility: hidden; }
  main iframe.ativa { visibility: visible; }
  @media (max-width: 640px) {
    header { grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: "titulo conta" "abas abas"; column-gap: 8px;
      padding: 8px 10px 0; }
    header h1 { font-size: 1.05rem; margin: 0 0 2px 4px; align-self: center; }
    .conta { padding-bottom: 0; }
    .conta { gap: 6px; }
    .conta a, .conta button { font-size: .88rem; padding: 4px 11px; }
    .conta button.tema { padding: 4px 8px; }
    nav.abas button { font-size: .95rem; padding: 7px 10px 9px; }
    /* as abas não cabem lado a lado: a linha rola para o lado, e as bordas esmaecidas mostram que há mais */
    nav.abas { -webkit-mask-image: linear-gradient(90deg, transparent, #000 14px, #000 calc(100% - 14px), transparent);
      mask-image: linear-gradient(90deg, transparent, #000 14px, #000 calc(100% - 14px), transparent); }
    nav.subabas { padding: 7px 10px; gap: 6px; }
    nav.subabas button { font-size: .88rem; padding: 3px 12px; }
  }
"""

SHELL_CSS_LOGIN = """  /* sem login: Sobre nós e os grupos; com login: só as abas restritas */
  body:not(.logado) nav.abas button.restrita, body.logado nav.abas button.publica { display: none; }
  dialog { border: 1px solid var(--line); border-radius: 14px; padding: 22px 24px; width: min(360px, calc(100vw - 32px));
    box-sizing: border-box; box-shadow: 0 18px 48px rgba(0, 0, 0, .22); color: var(--text); background: var(--surface); }
  dialog::backdrop { background: rgba(20, 22, 28, .45); }
  [data-tema="escuro"] dialog::backdrop { background: rgba(0, 0, 0, .6); }
  dialog h2 { margin: 0 0 14px; font-size: 1.25rem; }
  dialog label { display: block; font-size: .9rem; font-weight: 600; margin-bottom: 12px; }
  dialog input { display: block; width: 100%; box-sizing: border-box; margin-top: 4px; padding: 8px 10px; font: inherit;
    font-weight: 400; border: 1px solid var(--line-forte); border-radius: 8px; background: var(--bg); color: var(--text); }
  dialog input:focus { outline: 2px solid var(--accent); outline-offset: 0; border-color: var(--accent); }
  .erro { color: var(--erro); font-size: .88rem; margin: -4px 0 10px; }
  #login-campos[hidden] + .erro { margin-top: 0; }
  .acoes { display: flex; justify-content: flex-end; gap: 8px; margin-top: 6px; }
  .acoes button { font: inherit; border-radius: 999px; padding: 7px 16px; cursor: pointer; border: 1px solid var(--line);
    background: var(--surface); color: var(--text); }
  .acoes button.primario { background: var(--accent-fundo); border-color: var(--accent-fundo); color: #fff; font-weight: 600; }
"""

DIALOGO_LOGIN = """<dialog id="dlg-login" aria-labelledby="dlg-titulo">
  <form id="form-login">
    <h2 id="dlg-titulo">Login</h2>
    <div id="login-campos">
      <label>Usuário<input id="login-usuario" name="usuario" autocomplete="username" autocapitalize="none" spellcheck="false" required></label>
      <label>Senha<input id="login-senha" name="senha" type="password" autocomplete="current-password" required></label>
    </div>
    <p id="login-erro" class="erro" role="alert" hidden></p>
    <div class="acoes"><button type="button" id="login-cancelar">Cancelar</button><button type="submit" id="login-entrar" class="primario">Entrar</button></div>
  </form>
</dialog>
<script src="login/login.js"></script>
"""

SHELL_JS = """  // Cada página é um HTML estático independente, aberto num iframe (funciona com duplo clique, sem servidor).
  // Links diretos: ?aba=<grupo>&pagina=equipe (ou newsletter)&secao=<id da seção>  ·  ?aba=sobre  ·  ?aba=login
  // Gerado por gerador/site_gerar.py (não edite aqui: mude o conteúdo e gere de novo).
  const NOMES = @@NOMES@@;          // aba -> nome
  const GRUPOS = @@GRUPOS@@;        // abas que são grupos
  const PAGINAS = @@PAGINAS@@;      // sub-aba -> [arquivo, rótulo]
  const RESTRITAS = @@RESTRITAS@@;  // abas que pedem login -> página
  const EXTRAS = @@EXTRAS@@;        // abas que recebem os demais parâmetros do endereço -> valores padrão
  const LEGADO = { equipe: ["rocha_digital", "equipe"], newsletter: ["rocha_digital", "newsletter"] };   // links antigos
  const VERSAO = "@@VERSAO@@";   // muda quando o conteúdo muda, para o navegador não usar páginas antigas do cache
  const q = new URLSearchParams(location.search);
  const extras = new URLSearchParams(q);
  ["aba", "pagina", "secao", "login"].forEach((k) => extras.delete(k));   // ficam só os do visualizador
  const subabas = document.getElementById("subabas");
  const btnLogin = document.getElementById("btn-login");
  const ultima = {};   // última sub-aba aberta em cada grupo
  let atual = null;

  function caminho(aba, pag) {
    if (aba === "sobre") return "sobre/index.html";
    if (aba === "login") return "login/index.html";
    if (GRUPOS.includes(aba)) return aba + "/" + PAGINAS[pag][0];
    return RESTRITAS[aba];
  }
  function srcDe(aba, pag, secao) {
    const p = new URLSearchParams();
    if (aba in EXTRAS) (extras.toString() ? extras : new URLSearchParams(EXTRAS[aba])).forEach((v, k) => p.set(k, v));
    p.set("v", VERSAO);
    if (!(aba in RESTRITAS)) p.set("tema", temaAtual());   // a página já abre no modo certo
    return caminho(aba, pag) + "?" + p.toString() + (secao ? "#" + encodeURIComponent(secao) : "");
  }
  function quadro(aba, pag) {   // o iframe da página (criado só quando ela abre pela primeira vez)
    const id = "q-" + aba + (pag ? "-" + pag : "");
    let f = document.getElementById(id);
    if (!f) {
      f = document.createElement("iframe");
      f.id = id;
      f.title = NOMES[aba] + (pag ? ": " + PAGINAS[pag][1] : "");
      f.addEventListener("load", () => enviarTema(f));   // e confere o modo a cada carregamento
      document.querySelector("main").append(f);
    }
    return f;
  }

  function abrir(aba, pag, secao) {
    const ok = logado();
    if (LEGADO[aba]) [aba, pag] = LEGADO[aba];
    if (!(aba in NOMES)) aba = ok ? INICIO_LOGADO : "sobre";
    if ((aba in RESTRITAS) !== ok) {                 // aba do outro modo
      if (!ok) { pendente = aba; pedirLogin(); }     // aba restrita sem login: pede o login e abre depois
      aba = ok ? INICIO_LOGADO : "sobre";
    }
    pag = GRUPOS.includes(aba) ? (pag in PAGINAS ? pag : ultima[aba] || "sobre") : null;
    if (pag) ultima[aba] = pag;
    atual = aba;
    mostrarConta(ok);
    const f = quadro(aba, pag);
    if (!f.dataset.carregado) { f.setAttribute("src", srcDe(aba, pag, secao)); f.dataset.carregado = "1"; }
    document.querySelectorAll("main iframe").forEach((x) => x.classList.toggle("ativa", x === f));
    document.querySelectorAll("nav.abas button").forEach((b) => {
      b.classList.toggle("ativa", b.dataset.aba === aba);
      if (b.dataset.aba === aba) b.scrollIntoView({ block: "nearest", inline: "nearest" });
    });
    btnLogin.classList.toggle("ativa", aba === "login");
    subabas.hidden = !pag;
    subabas.querySelectorAll("button").forEach((b) => b.classList.toggle("ativa", b.dataset.pagina === pag));
    const busca = extras.toString();
    history.replaceState(null, "", location.pathname + (busca ? "?" + busca : "") + "#" + aba + (pag ? "/" + pag : ""));
  }

  document.querySelectorAll("nav.abas button").forEach((b) => b.onclick = () => abrir(b.dataset.aba));
  subabas.querySelectorAll("button").forEach((b) => b.onclick = () => abrir(atual, b.dataset.pagina));
  document.getElementById("inicio").onclick = (e) => { e.preventDefault(); abrir(logado() ? INICIO_LOGADO : "sobre", "sobre"); };
  btnLogin.onclick = () => abrir("login");
  // as páginas pedem para trocar de aba (links com data-ir) ou para abrir o login dos dados; só vale para mensagens
  // das nossas páginas
  addEventListener("message", (e) => {
    const d = e.data;
    if (!d || ![...document.querySelectorAll("main iframe")].some((f) => f.contentWindow === e.source)) return;
    if (d.tipo === "ia-lamce-abrir") abrir(String(d.aba), d.pagina ? String(d.pagina) : null);
    else if (d.tipo === "ia-lamce-login-dados") entrarDados();
  });
"""

SHELL_JS_PUBLICO = """  // versão pública: sem abas restritas; o cartão "Dados Rocha Digital" da página de login leva à plataforma do LAMCE
  const INICIO_LOGADO = "sobre";
  let pendente = null;
  function logado() { return false; }
  function iniciarLogin() { return Promise.resolve(); }
  function pedirLogin() {}
  function entrarDados() {}
  function mostrarConta() {}
"""

SHELL_JS_LOGIN = """  // Login dos dados (abas restritas). Quem confere usuário e senha é login/login.js (window.IA_LAMCE_LOGIN), um
  // arquivo à parte que pode ser trocado pelo login de um servidor; aqui fica só a tela: sem login aparecem Sobre nós
  // e os grupos; com login, só as abas restritas. Se login.js faltar, der erro ou não responder, o resto do site
  // funciona igual, só sem as abas restritas.
  const LOGIN = window.IA_LAMCE_LOGIN || null;
  const INICIO_LOGADO = Object.keys(RESTRITAS)[0];
  const ESPERA_INICIO = 4000, ESPERA_ENTRAR = 20000;   // ms; depois disso, o login conta como sem resposta
  let sessao = false;    // o login confirmou a entrada
  let pendente = null;   // aba restrita pedida antes do login (link direto)
  function logado() { return sessao; }
  function perguntar(nome, espera, ...args) {   // chama login.js sem deixar um erro ou uma demora travar o site
    return new Promise((ok, falha) => {
      if (!LOGIN || typeof LOGIN[nome] !== "function") { falha(new Error(`login/login.js sem ${nome}()`)); return; }
      const relogio = setTimeout(() => falha(new Error(`${nome}() não respondeu`)), espera);
      Promise.resolve().then(() => LOGIN[nome](...args))
        .then((v) => { clearTimeout(relogio); ok(v); }, (e) => { clearTimeout(relogio); falha(e); });
    });
  }
  function iniciarLogin() {   // antes da primeira aba: já há sessão aberta?
    if (!LOGIN) { console.warn("login/login.js não carregou: o site abre sem as abas restritas."); return Promise.resolve(); }
    return perguntar("ativo", ESPERA_INICIO).then((v) => { sessao = v === true; }, (e) => console.warn("login:", e));
  }

  const dlg = document.getElementById("dlg-login");
  const campos = document.getElementById("login-campos");
  const campoUsuario = document.getElementById("login-usuario");
  const campoSenha = document.getElementById("login-senha");
  const erro = document.getElementById("login-erro");
  const btnEntrar = document.getElementById("login-entrar");
  const btnCancelar = document.getElementById("login-cancelar");
  const btnSair = document.getElementById("btn-sair");
  let conferindo = false;

  function mostrarConta(ok) {
    document.body.classList.toggle("logado", ok);
    btnLogin.hidden = ok; btnSair.hidden = !ok;
  }
  function pedirLogin() {
    if (LOGIN && typeof LOGIN.irParaLogin === "function") {   // login em outra página (por exemplo, a do LAMCE)
      try { LOGIN.irParaLogin(pendente || INICIO_LOGADO); } catch (e) { console.warn("login:", e); }
      return;
    }
    const pronto = !!(LOGIN && typeof LOGIN.entrar === "function");
    campos.hidden = !pronto; btnEntrar.hidden = !pronto;
    btnCancelar.textContent = pronto ? "Cancelar" : "Fechar";
    erro.textContent = "O login dos dados não está disponível agora.";
    erro.hidden = pronto;
    campoSenha.value = "";
    if (!dlg.open) dlg.showModal();
    (pronto ? campoUsuario : btnCancelar).focus();
  }
  function entrarDados() { pendente = null; pedirLogin(); }
  document.getElementById("form-login").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (conferindo) return;
    conferindo = true; btnEntrar.disabled = true; erro.hidden = true;
    let ok = false, falhou = false;
    try { ok = (await perguntar("entrar", ESPERA_ENTRAR, campoUsuario.value.trim(), campoSenha.value)) === true; }
    catch (err) { falhou = true; console.warn("login:", err); }
    conferindo = false; btnEntrar.disabled = false;
    if (!ok) {
      erro.textContent = falhou ? "Não foi possível conferir agora. Tente de novo." : "Usuário ou senha incorretos.";
      erro.hidden = false; campoSenha.value = ""; campoSenha.focus();
      return;
    }
    sessao = true;
    const destino = pendente || INICIO_LOGADO;
    pendente = null; campoSenha.value = "";
    if (dlg.open) dlg.close();
    abrir(destino);
  });
  btnCancelar.onclick = () => dlg.close();
  dlg.addEventListener("close", () => { pendente = null; campoSenha.value = ""; });
  btnSair.onclick = async () => {
    btnSair.disabled = true;
    try { await perguntar("sair", ESPERA_ENTRAR); } catch (e) { console.warn("login:", e); }
    btnSair.disabled = false;
    sessao = false;
    for (const id of Object.keys(RESTRITAS)) {     // descarrega as abas restritas
      const f = document.getElementById("q-" + id);
      if (f) { f.setAttribute("src", "about:blank"); delete f.dataset.carregado; }
    }
    abrir("sobre");
  };
"""

SHELL_JS_INICIO = """  // endereço #grupo/página (o mesmo que o site escreve ao trocar de aba)
  function lerHash() {
    try {
      const [aba, pag] = decodeURIComponent(location.hash.slice(1)).split("/");
      return [aba || "sobre", pag || null, null];
    } catch (e) { return ["sobre", null, null]; }   // endereço malformado
  }
  addEventListener("hashchange", () => abrir(...lerHash()));   // #... trocado à mão, com a página aberta
  // aba inicial: a do link direto (?aba=...) ou a do endereço (#grupo/página); sem nada, Sobre nós
  let ini = q.get("aba") ? [q.get("aba"), q.get("pagina"), q.get("secao")] : lerHash();
  if (ini[0] === "sobre" && ini[2] && !["sobre", "grupos", "parceiros"].includes(ini[2]) && GRUPOS.includes("rocha_digital"))
    ini = ["rocha_digital", "sobre", ini[2]];   // links antigos, de quando o site era só do Rocha Digital
  iniciarLogin().then(() => {   // o login diz antes se já há sessão aberta
    abrir(...ini);
    if (q.get("login") === "dados") entrarDados();   // cartão "Dados Rocha Digital" aberto fora do site
  });
"""

# login padrão dos dados (site completo): arquivo à parte, que pode ser trocado sem mexer no resto do site
MARCA_LOGIN = "// IA-LAMCE · login padrão dos dados"
LOGIN_JS = MARCA_LOGIN + """ (gerado por site_gerar.py; apague esta linha se trocar o arquivo)
/* Login dos Dados Rocha Digital (abas restritas do site completo).

   Este é o único arquivo que decide quem entra: o site (index.html) só usa as funções de window.IA_LAMCE_LOGIN,
   abaixo. Para usar o login de um servidor (o do LAMCE, por exemplo), troque este arquivo por outro com as mesmas
   funções (exemplo no LEIAME.txt). Se ele faltar, der erro ou não responder, o site abre normalmente, só sem as abas
   restritas.

     ativo()                 -> Promise<boolean>  há uma sessão aberta? (o site pergunta ao abrir)
     entrar(usuario, senha)  -> Promise<boolean>  confere usuário e senha; true = entrou
     sair()                  -> Promise           encerra a sessão
     irParaLogin(aba)        opcional: se existir, o site chama esta função em vez de mostrar a janela de usuário e
                             senha (por exemplo, para ir à página de login do servidor, que depois volta para
                             index.html?aba=<aba>)

   Este login padrão funciona sem servidor, até com duplo clique no index.html: confere o hash SHA-256 de
   "rocha-digital:<usuário>:<senha>" (usuário em minúsculas; a senha não fica aqui) e guarda a sessão no navegador
   (sessionStorage, até fechar a aba). Ele só mostra ou esconde as abas: os arquivos delas continuam acessíveis a quem
   souber o endereço. Os hashes são gravados por site_login_definir.py e mantidos quando o site é gerado de novo.
*/
(function () {
  "use strict";
  const ACESSOS = @@ACESSOS@@;   // site_login_definir.py
  const SAL = "rocha-digital";
  const CHAVE = "rocha_digital_login";

  // SHA-256 (texto UTF-8 -> hex), em JavaScript puro para funcionar também com duplo clique (file://)
  @@SHA256@@

  let sessao = false;   // se o navegador bloquear o sessionStorage, a sessão vale enquanto a página estiver aberta
  function marcar(v) {
    sessao = v;
    try { if (v) sessionStorage.setItem(CHAVE, "1"); else sessionStorage.removeItem(CHAVE); } catch (e) { /* sem storage */ }
  }

  window.IA_LAMCE_LOGIN = {
    async ativo() {
      try { return sessionStorage.getItem(CHAVE) === "1" || sessao; } catch (e) { return sessao; }
    },
    async entrar(usuario, senha) {
      const ok = ACESSOS.includes(sha256(`${SAL}:${String(usuario).trim().toLowerCase()}:${senha}`));
      if (ok) marcar(true);
      return ok;
    },
    async sair() { marcar(false); },
  };
})();
"""


def escrever_login(saida, acessos):
    """login/login.js do site completo: o login padrão, com os hashes de site_login_definir.py. Um login/login.js
    trocado (sem a primeira linha do login padrão) fica como está. Devolve o caminho relativo do arquivo."""
    destino = Path(saida) / "login" / "login.js"
    if destino.exists() and not destino.read_text(encoding="utf-8", errors="replace").lstrip("﻿").startswith(MARCA_LOGIN):
        print("  login/login.js não é o login padrão (foi trocado): mantido como está.")
    else:
        lista = "[" + ", ".join(f'"{h}"' for h in acessos) + "]"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(LOGIN_JS.replace("@@ACESSOS@@", lista).replace("@@SHA256@@", SHA256_JS), encoding="utf-8")
    return "login/login.js"


def shell(geral, grupos, versao, completo=None):
    """index.html: título, abas (Sobre nós + grupos), sub-abas do grupo, login e os iframes das páginas."""
    restritas = (completo or {}).get("restritas", {})
    titulo = geral.get("titulo", "IA-LAMCE")
    abas = ['<button class="publica" data-aba="sobre">Sobre nós</button>']
    abas += [f'<button class="publica" data-aba="{g.id}">{esc(g.nome)}</button>' for g in grupos]
    abas += [f'<button class="restrita" data-aba="{k}">{esc(r)}</button>' for k, (r, _) in restritas.items()]
    rotulo = {"newsletter": "<em>Newsletter</em>"}
    subabas = "".join(f'<button data-pagina="{k}">{rotulo.get(k, esc(r))}</button>' for k, (_, r) in PAGINAS.items())
    if completo:
        conta = (f'<button id="btn-login" type="button">{ICO_PESSOA}Login</button>\n'
                 f'    <button id="btn-sair" type="button" hidden>{ICO_SAIR}Sair</button>')
        css, dialogo, js_modo = SHELL_CSS + SHELL_CSS_LOGIN, DIALOGO_LOGIN, SHELL_JS_LOGIN
    else:
        conta = f'<button id="btn-login" type="button">{ICO_PESSOA}Login</button>'
        css, dialogo, js_modo = SHELL_CSS, "", SHELL_JS_PUBLICO
    nomes = {"sobre": "Sobre nós", "login": "Login", **{g.id: g.nome for g in grupos},
             **{k: r for k, (r, _) in restritas.items()}}
    js = (SHELL_JS.replace("@@NOMES@@", json.dumps(nomes, ensure_ascii=False))
          .replace("@@GRUPOS@@", json.dumps([g.id for g in grupos]))
          .replace("@@PAGINAS@@", json.dumps({k: [a, r] for k, (a, r) in PAGINAS.items()}, ensure_ascii=False))
          .replace("@@RESTRITAS@@", json.dumps({k: p for k, (_, p) in restritas.items()}))
          .replace("@@EXTRAS@@", json.dumps((completo or {}).get("extras", {})))
          .replace("@@VERSAO@@", versao))
    return f'''<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(titulo)}</title>
<meta name="description" content="{esc(geral.get("descricao", ""))}">
<script>
{TEMA_INICIO_JS}</script>
<style>
{TEMA_CSS}{css}</style>
</head>
<body>
<header>
  <h1><a id="inicio" href="index.html">{esc(titulo)}</a></h1>
  <nav class="abas" aria-label="Abas">
    {"".join(abas)}
  </nav>
  <div class="conta">
    {BOTAO_TEMA}
    {conta}
  </div>
</header>
<nav class="subabas" id="subabas" aria-label="Páginas do grupo" hidden>
  {subabas}
</nav>
<main></main>
{dialogo}<script>
{js}{js_modo}{TEMA_SHELL_JS}{SHELL_JS_INICIO}</script>
</body>
</html>
'''


# ---------------- geração ----------------
def copiar_imagens(imagens, saida, grupos):
    """imagens/comum/* -> comum/img/*; imagens/<grupo>/* -> <grupo>/img/*. Devolve os caminhos copiados."""
    feitos = set()
    for origem, destino in [("comum", "comum/img")] + [(g.id, f"{g.id}/img") for g in grupos]:
        pasta = imagens / origem
        if not pasta.is_dir():
            continue
        for arq in sorted(pasta.rglob("*")):
            if arq.is_file():
                rel = f"{destino}/{arq.relative_to(pasta).as_posix()}"
                (saida / rel).parent.mkdir(parents=True, exist_ok=True)
                if (saida / rel).resolve() != arq.resolve():
                    shutil.copy2(arq, saida / rel)
                feitos.add(rel)
    return feitos


def verificar(saida, paginas):
    """Imagens e links internos que apontam para arquivos que não existem (lista "página -> arquivo")."""
    faltam = []
    for rel, texto in paginas.items():
        if not rel.endswith(".html"):
            continue
        base = (saida / rel).parent
        for alvo in re.findall(r'(?:src|href)="([^"]+)"', texto):
            alvo = html.unescape(alvo).split("#")[0].split("?")[0]
            if not alvo or re.match(r"^[a-z]+:", alvo) or alvo.startswith("//"):
                continue
            if not (base / alvo).exists():
                faltam.append(f"{rel} -> {alvo}")
    return sorted(set(faltam))


def gerar(saida, conteudo=RAIZ / "conteudo", imagens=RAIZ / "imagens", completo=None, problemas=None):
    """Gera o site em saida e devolve os caminhos (relativos a saida) de tudo o que foi gerado ou copiado.

    completo=None: só o conteúdo do repositório (o cartão Dados leva a login_dados). Para o site completo do Rocha
    Digital, completo é um dict com restritas {aba: (rótulo, página)}, extras {aba: {parâmetro: valor padrão}},
    links_extra {id do trabalho: [links]} e acessos (hashes do login padrão, que vão para login/login.js; ver
    escrever_login).
    problemas: lista que recebe os links internos quebrados, em vez de mostrá-los (usado por --verificar)."""
    saida = Path(saida)
    geral, grupos = carregar(Path(conteudo))
    for g in grupos:
        g.links_extra = (completo or {}).get("links_extra", {})
    feitos = copiar_imagens(Path(imagens), saida, grupos)   # antes das páginas: as dimensões das figuras vêm delas

    estilo = TEMA_CSS + CSS
    css_v = hashlib.sha1(estilo.encode("utf-8")).hexdigest()[:8]
    paginas = {"comum/style.css": estilo,
               "sobre/index.html": pagina(geral, "Sobre nós", pagina_geral(geral, grupos), css_v),
               "login/index.html": pagina(geral, "Login", pagina_login(geral, completo), css_v)}
    for g in grupos:
        paginas[f"{g.id}/index.html"] = pagina(geral, g.nome, pagina_grupo(g, saida), css_v, cartao_autor(g))
        paginas[f"{g.id}/equipe.html"] = pagina(geral, f"Equipe · {g.nome}", pagina_equipe(g), css_v)
        paginas[f"{g.id}/newsletter.html"] = pagina(geral, f"Newsletter · {g.nome}", pagina_newsletter(g, saida), css_v)
    versao = hashlib.sha1("".join(paginas[k] for k in sorted(paginas)).encode("utf-8")).hexdigest()[:10]
    paginas["index.html"] = shell(geral, grupos, versao, completo)

    for rel, texto in paginas.items():
        destino = saida / rel
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")
    feitos |= set(paginas)
    if completo:   # login dos dados: arquivo à parte, que pode ser trocado sem mexer no resto do site
        feitos.add(escrever_login(saida, completo.get("acessos", [])))
    faltam = verificar(saida, paginas)
    if problemas is not None:
        problemas.extend(faltam)
        return feitos
    for f in faltam:
        print("  AVISO: arquivo não encontrado:", f)
    print(f"site {'completo' if completo else 'só com o conteúdo'} gerado em {saida}: Sobre nós + "
          f"{', '.join(g.nome for g in grupos)} (versão {versao})")
    return feitos


CSS = """* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body { margin: 0; font-family: "Source Sans 3", "Segoe UI", system-ui, -apple-system, Roboto, sans-serif; color: var(--text);
  background: var(--bg); line-height: 1.5; -webkit-text-size-adjust: 100%;
  min-height: 100vh; display: flex; flex-direction: column; }   /* rodapé sempre no fim, mesmo em página curta */
.wrap { flex: 1 0 auto; width: 100%; max-width: 1180px; margin: 0 auto; padding: 18px 28px 60px; }
a { color: var(--link); }
nav.sub { position: sticky; top: 0; z-index: 2; background: var(--bg); display: flex; gap: 8px;
  padding: 10px 0; border-bottom: 1px solid var(--line); margin-bottom: 8px; overflow-x: auto; }
nav.sub a { flex: none; text-decoration: none; color: var(--text); border: 1px solid var(--line); border-radius: 999px;
  padding: 5px 14px; font-size: .92rem; }
nav.sub a:hover { border-color: var(--accent); color: var(--accent); }
section, .trabalho { scroll-margin-top: 62px; }
h2 { font-size: 1.6rem; margin: 22px 0 14px; }
h3.grupo { font-size: 1.2rem; margin: 30px 0 12px; padding-bottom: 4px; border-bottom: 2px solid var(--line); }
h4.subgrupo { font-size: 1rem; font-weight: 600; color: var(--muted); margin: 18px 0 10px; }
.pill { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--line); border-radius: 999px;
  padding: 4px 12px; font-size: .85rem; text-decoration: none; color: var(--text); background: var(--surface); }
.pill:hover { border-color: var(--accent); color: var(--accent); }
.pill svg { width: 15px; height: 15px; }
.links { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }

/* equipe */
.pessoa { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px; }
.pessoa .foto { width: 88px; height: 88px; border-radius: 50%; object-fit: cover; flex: none; background: var(--soft); }
.pessoa .topo { display: flex; gap: 14px; align-items: center; }
.pessoa h3 { font-size: 1.05rem; margin: 0; line-height: 1.25; }
.pessoa .bio { font-size: .9rem; margin: 12px 0 0; text-align: justify; hyphens: auto; }
.pessoa.coord { display: flex; gap: 26px; align-items: flex-start; border: 2px solid var(--accent);
  background: linear-gradient(180deg, var(--coord-topo), var(--surface) 60%); padding: 22px 26px; margin-bottom: 18px; }
.pessoa.coord .foto { width: 150px; height: 150px; }
.pessoa.coord h3 { font-size: 1.4rem; margin-top: 6px; }
.pessoa.coord .bio { font-size: .95rem; }
.selo { display: inline-block; background: var(--accent-fundo); color: #fff; font-size: .78rem; font-weight: 700;
  letter-spacing: .04em; text-transform: uppercase; border-radius: 999px; padding: 3px 12px; }
.grade-equipe { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 16px; }

/* sobre nós e sobre o grupo */
.lead { font-size: 1.05rem; margin: 0 0 6px; text-align: justify; hyphens: auto; }
.lead + .lead { margin-top: 12px; }
.grade-info { display: flex; flex-wrap: wrap; gap: 14px; }   /* a última linha se estica: sem cartão sobrando */
.grade-info > .info-card { flex: 1 1 300px; }
.info-card { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; }
.info-card h4 { font-size: 1rem; margin: 0 0 6px; line-height: 1.3; }
.info-card p { font-size: .9rem; margin: 0; text-align: justify; hyphens: auto; }

/* produção */
.trabalho { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 3fr); gap: 22px; align-items: start;
  border: 1px solid var(--line); border-radius: 12px; padding: 18px; margin-bottom: 16px; background: var(--surface); }
.trabalho .fig { margin: 0; }
.trabalho .fig img { width: 100%; height: auto; display: block; border-radius: 6px; border: 1px solid var(--line); background: #fff; }
.trabalho.sem-fig { grid-template-columns: 1fr; }
.trabalho.sem-fig .corpo { max-width: 920px; }
.trabalho figcaption { font-size: .78rem; color: var(--muted); margin-top: 6px; text-align: justify; }
.trabalho h3 { font-size: 1.12rem; margin: 2px 0 6px; line-height: 1.3; }
.trabalho h3 a { color: var(--text); text-decoration: none; }
.trabalho h3 a:hover { color: var(--accent); }
.meta { margin: 0; font-size: .88rem; color: var(--muted); }
.ano { display: inline-block; background: var(--text); color: var(--bg); border-radius: 6px; padding: 0 8px; font-size: .8rem;
  font-weight: 700; margin-right: 4px; }
.autores { font-size: .9rem; margin: 0; text-align: justify; }
.resumo { margin-top: 12px; }
.resumo summary { cursor: pointer; font-weight: 600; font-size: .92rem; }
.resumo p { font-size: .9rem; margin: 6px 0 0; text-align: justify; hyphens: auto; }
ul.congressos { list-style: none; padding: 0; margin: 8px 0 0; }
ul.congressos li { display: flex; gap: 10px; align-items: baseline; padding: 10px 0; border-bottom: 1px solid var(--line);
  font-size: .9rem; }
ul.congressos li .ano { flex: none; }
ul.congressos li > span:last-child { text-align: justify; }

/* cartão do autor nas citações */
.autor-equipe { cursor: help; text-decoration: underline dotted var(--sublinhado); text-underline-offset: 3px; }
.autor-equipe:hover, .autor-equipe:focus-visible { color: var(--accent); outline: none; }
#cartao-autor { position: fixed; z-index: 50; background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  box-shadow: 0 12px 32px var(--sombra-forte); padding: 14px 16px; font-size: .85rem; line-height: 1.45; text-align: left; }
#cartao-autor[hidden] { display: none; }
#cartao-autor .ca-topo { display: flex; gap: 12px; align-items: center; margin-bottom: 8px; }
#cartao-autor img { width: 58px; height: 58px; border-radius: 50%; object-fit: cover; flex: none; }
#cartao-autor strong { display: block; font-size: 1rem; line-height: 1.25; }
#cartao-autor .selo { font-size: .66rem; padding: 2px 9px; margin-bottom: 4px; }
#cartao-autor p { margin: 0; text-align: justify; hyphens: auto; }

/* newsletter (microblog) */
.feed { max-width: 760px; margin: 0 auto; }
.post { background: var(--surface); border: 1px solid var(--line); border-radius: 14px; padding: 20px 22px; margin-bottom: 22px;
  scroll-margin-top: 16px; }
.post-topo { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: .85rem; color: var(--muted); }
.post-topo time { font-weight: 600; }
.tag { border: 1px solid var(--line); border-radius: 999px; padding: 1px 10px; font-size: .78rem; }
.post-titulo { font-size: 1.35rem; line-height: 1.3; margin: 8px 0 14px; }
.post-fig { margin: 0 0 14px; }
.post-fig img { width: 100%; height: auto; display: block; border-radius: 10px; }
.post-fig figcaption { font-size: .78rem; color: var(--muted); margin-top: 6px; text-align: justify; }
.post-corpo p { margin: 0 0 12px; text-align: justify; hyphens: auto; }
.prazos { background: var(--soft); border-left: 4px solid var(--accent); border-radius: 8px; padding: 12px 16px; margin: 4px 0 14px; }
.prazos h4 { margin: 0 0 8px; font-size: 1rem; }
.prazos dl { display: grid; grid-template-columns: max-content 1fr; gap: 6px 16px; margin: 0; font-size: .92rem; }
.prazos dt { font-weight: 700; font-variant-numeric: tabular-nums; }
.prazos dd { margin: 0; }
.post-autor { display: flex; gap: 14px; align-items: flex-start; border-top: 1px solid var(--line); margin-top: 16px;
  padding-top: 16px; }
.post-autor .foto { width: 64px; height: 64px; border-radius: 50%; object-fit: cover; flex: none; }
.post-autor .rotulo { display: block; font-size: .72rem; text-transform: uppercase; letter-spacing: .06em; color: var(--muted);
  font-weight: 700; }
.post-autor strong { display: block; font-size: 1.02rem; }
.post-autor .bio { font-size: .86rem; margin: 6px 0 0; text-align: justify; hyphens: auto; }

/* rodapé: faixa na largura toda da página, com os parceiros (CENPES na primeira linha, em destaque) e o LinkedIn */
.rodape { flex: none; background: var(--rodape); border-top: 1px solid var(--rodape-linha); padding: 30px 28px 36px; text-align: center; }
.rodape-conteudo { max-width: 1180px; margin: 0 auto; }
.rodape h2 { font-size: .78rem; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; color: var(--muted);
  margin: 0 0 16px; }
.parceiros { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; justify-content: center; gap: 14px; }
.parceiros + .parceiros { margin-top: 14px; }
.parceiros li { display: flex; flex: 0 1 280px; min-width: 200px; }
.parceiros li.principal { flex-basis: 460px; }
.parceiro { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 10px; padding: 16px 18px 12px;
  background: var(--surface); border: 1px solid var(--line); border-radius: 12px; text-decoration: none; color: var(--text);
  transition: border-color .15s, box-shadow .15s; }
.parceiro:hover, .parceiro:focus-visible { border-color: var(--accent); box-shadow: 0 6px 18px var(--sombra); }
.parceiro:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.parceiro .logo { display: block; width: 100%; height: 72px; }
.parceiro .logo img { display: block; width: 100%; height: 100%; object-fit: contain; }
.parceiro .nome { font-size: .86rem; line-height: 1.35; }
.parceiro .nome strong { letter-spacing: .04em; white-space: nowrap; }
.parceiro:hover .nome strong, .parceiro:focus-visible .nome strong { color: var(--accent); }
.principal .parceiro { border: 2px solid var(--accent); padding: 18px 24px 12px; }
.principal .parceiro .logo { height: 56px; }
.principal .parceiro .nome { font-size: .92rem; }
.rodape h2.redes-titulo { margin: 26px 0 12px; }
.redes { display: flex; flex-wrap: wrap; justify-content: center; gap: 10px; }
.redes .pill { font-size: .9rem; padding: 6px 14px; }
.redes .pill svg { width: 16px; height: 16px; color: var(--linkedin); }

/* sobre nós (geral): cartões dos grupos */
.grade-grupos { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 16px; }
.grupo-card { display: flex; flex-direction: column; background: var(--surface); border: 1px solid var(--line);
  border-top: 4px solid var(--accent); border-radius: 12px; padding: 16px 18px; }
.grupo-card h3 { font-size: 1.15rem; margin: 0 0 6px; }
.grupo-card p { flex: 1; font-size: .92rem; margin: 0; text-align: justify; hyphens: auto; }
.pill.primaria { background: var(--accent-fundo); border-color: var(--accent-fundo); color: #fff; font-weight: 600; }
.pill.primaria:hover { background: var(--accent-fundo-hover); border-color: var(--accent-fundo-hover); color: #fff; }
.vazio { color: var(--muted); font-style: italic; }

/* login: dados e editores do site */
.grade-login { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 14px; margin-bottom: 8px; }
.login-card { display: flex; flex-direction: column; gap: 4px; background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  padding: 16px 18px; color: inherit; text-decoration: none; transition: border-color .15s, box-shadow .15s; }
.login-card:hover, .login-card:focus-visible { border-color: var(--accent); box-shadow: 0 6px 18px var(--sombra); text-decoration: none; }
.login-card:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.login-card .rotulo { font-size: .72rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.login-card h3 { font-size: 1.08rem; margin: 0; }
.login-card:hover h3 { color: var(--accent); }
.login-card p { font-size: .9rem; margin: 0; color: var(--muted); }
.login-card.dados { border-top: 4px solid var(--accent); }

/* modo escuro: os logos dos parceiros foram feitos para fundo branco */
[data-tema="escuro"] .parceiro .logo { background: #f4f5f7; border-radius: 8px; padding: 6px 10px; }

@media (max-width: 860px) {
  .trabalho { grid-template-columns: 1fr; }
}
@media (max-width: 640px) {
  .wrap { padding: 8px 14px 40px; }
  .rodape { padding: 24px 14px 28px; }
  h2 { font-size: 1.35rem; }
  .pessoa.coord { flex-direction: column; align-items: center; text-align: center; padding: 18px; }
  .pessoa.coord .links { justify-content: center; }
  .pessoa.coord .bio { text-align: justify; }
  .pessoa.coord .foto { width: 120px; height: 120px; }
  .grade-equipe { grid-template-columns: 1fr; }
  .trabalho { padding: 14px; gap: 14px; }
  .post { padding: 16px; }
  .post-titulo { font-size: 1.15rem; }
  .prazos dl { grid-template-columns: 1fr; gap: 0; }
  .prazos dd { margin-bottom: 8px; }
}
"""

CARTAO_JS = """  // Citações: passar o mouse (ou tocar) no nome de um membro da equipe mostra o cartão com foto, nome e descrição,
  // os mesmos da aba Equipe (dados em window.EQUIPE, gerados junto com a página).
  (function () {
    const cartao = document.getElementById("cartao-autor");
    let atual = null, fechar = null;
    function preencher(m) {
      const img = document.createElement("img");
      img.src = m.foto; img.alt = "";
      const titulo = document.createElement("div");
      if (m.selo) {
        const selo = document.createElement("span");
        selo.className = "selo"; selo.textContent = m.selo;
        titulo.append(selo);
      }
      const nome = document.createElement("strong");
      nome.textContent = m.nome;
      titulo.append(nome);
      const topo = document.createElement("div");
      topo.className = "ca-topo";
      topo.append(img, titulo);
      const bio = document.createElement("p");
      bio.textContent = m.bio;
      cartao.replaceChildren(topo, bio);
    }
    function mostrar(el) {
      const info = (window.EQUIPE || {})[el.dataset.p];
      if (!info) return;
      clearTimeout(fechar);
      if (atual !== el) { preencher(info); atual = el; }
      cartao.hidden = false;
      const m = 8, r = el.getBoundingClientRect(), w = Math.min(380, innerWidth - 2 * m);
      cartao.style.width = w + "px";
      const h = cartao.offsetHeight;
      let y = r.bottom + 6;
      if (y + h > innerHeight - m && r.top - 6 - h >= m) y = r.top - 6 - h;   // sem espaço embaixo: abre em cima
      cartao.style.left = Math.max(m, Math.min(r.left, innerWidth - m - w)) + "px";
      cartao.style.top = Math.max(m, y) + "px";
      el.setAttribute("aria-describedby", "cartao-autor");
    }
    function esconder() {
      clearTimeout(fechar);
      if (atual) atual.removeAttribute("aria-describedby");
      cartao.hidden = true;
      atual = null;
    }
    function esconderLogo() { clearTimeout(fechar); fechar = setTimeout(esconder, 150); }
    const nomeEm = (t) => t instanceof Element && t.closest(".autor-equipe");
    const noCartao = (t) => t instanceof Element && t.closest("#cartao-autor");
    document.addEventListener("mouseover", (e) => {
      const el = nomeEm(e.target);
      if (el) mostrar(el); else if (noCartao(e.target)) clearTimeout(fechar);
    });
    document.addEventListener("mouseout", (e) => { if (nomeEm(e.target) || noCartao(e.target)) esconderLogo(); });
    document.addEventListener("focusin", (e) => { const el = nomeEm(e.target); if (el) mostrar(el); });
    document.addEventListener("focusout", (e) => { if (nomeEm(e.target)) esconderLogo(); });
    document.addEventListener("click", (e) => {          // toque no celular
      const el = nomeEm(e.target);
      if (el) mostrar(el); else if (!noCartao(e.target)) esconder();
    });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") esconder(); });
    addEventListener("scroll", esconder, { passive: true });
    addEventListener("resize", esconder);
  })();
"""

SHA256_JS = """function sha256(texto) {
    const K = [0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98,
      0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6,
      0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3,
      0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e,
      0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116,
      0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814,
      0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2];
    const ror = (x, n) => (x >>> n) | (x << (32 - n));
    const dados = new TextEncoder().encode(texto);
    const total = Math.ceil((dados.length + 9) / 64) * 64;
    const m = new Uint8Array(total);
    m.set(dados); m[dados.length] = 0x80;
    const dv = new DataView(m.buffer);
    const bits = dados.length * 8;
    dv.setUint32(total - 8, Math.floor(bits / 0x100000000)); dv.setUint32(total - 4, bits >>> 0);
    let H = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    const w = new Int32Array(64);
    for (let i = 0; i < total; i += 64) {
      for (let t = 0; t < 16; t++) w[t] = dv.getInt32(i + 4 * t);
      for (let t = 16; t < 64; t++) {
        const s0 = ror(w[t - 15], 7) ^ ror(w[t - 15], 18) ^ (w[t - 15] >>> 3);
        const s1 = ror(w[t - 2], 17) ^ ror(w[t - 2], 19) ^ (w[t - 2] >>> 10);
        w[t] = (w[t - 16] + s0 + w[t - 7] + s1) | 0;
      }
      let [a, b, c, d, e, f, g, h] = H;
      for (let t = 0; t < 64; t++) {
        const t1 = (h + (ror(e, 6) ^ ror(e, 11) ^ ror(e, 25)) + ((e & f) ^ (~e & g)) + K[t] + w[t]) | 0;
        const t2 = ((ror(a, 2) ^ ror(a, 13) ^ ror(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) | 0;
        h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
      }
      H = [a, b, c, d, e, f, g, h].map((x, k) => (H[k] + x) | 0);
    }
    return H.map((x) => (x >>> 0).toString(16).padStart(8, "0")).join("");
  }"""


# ---------------- conferência do conteúdo (--verificar) ----------------
CHAVES_GERAL = {"titulo", "descricao", "sobre", "grupos", "parceiros", "linkedin", "login_dados"}
CHAVES_GRUPO = {"descricao", "expertise", "coordenador", "equipe", "artigos", "revisao", "completos", "resumos",
                "postagens"}
CHAVES_PESSOA = {"id", "nome", "papel", "foto", "bio", "lattes", "linkedin"}
CHAVES_TRABALHO = {"id", "ano", "titulo", "autores", "veiculo", "doi", "links", "figura", "credito", "abstract", "idioma"}
CHAVES_RESUMO = {"id", "ano", "titulo", "autores", "evento", "doi"}
CHAVES_POSTAGEM = {"id", "data", "autor", "tags", "titulo", "imagem", "paragrafos", "prazos", "links"}
IMAGEM_GRANDE = 1_000_000   # bytes: acima disso, a imagem deixa o site lento


def verificar_conteudo(conteudo=RAIZ / "conteudo", imagens=RAIZ / "imagens", gerar_teste=True):
    """Confere o conteúdo: JSON válido, campos e tipos, datas (dd/mm/aaaa), links, DOIs, imagens e ids. Com
    gerar_teste, gera o site numa pasta temporária e procura links internos quebrados.
    Devolve (erros, avisos, legivel): os erros devem ser corrigidos antes de publicar; os avisos, só conferidos;
    legivel diz se todos os arquivos JSON puderam ser lidos (sem isso, o site não pode ser gerado)."""
    conteudo, imagens = Path(conteudo), Path(imagens)
    erros, avisos = [], []
    legivel = True

    def ler(arq):
        nonlocal legivel
        try:
            return json.loads(arq.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            erros.append(f"{arq.name}: arquivo não encontrado")
        except UnicodeDecodeError:
            erros.append(f"{arq.name}: o arquivo precisa estar salvo em UTF-8")
        except json.JSONDecodeError as e:
            erros.append(f"{arq.name}, linha {e.lineno}, coluna {e.colno}: JSON inválido ({e.msg}). Confira vírgulas, "
                         "aspas e chaves perto desse ponto.")
        legivel = False
        return None

    def eh_texto(v):
        return isinstance(v, str)

    def lista(onde, v, nome):
        if v is None:
            return []
        if not isinstance(v, list):
            erros.append(f"{onde}: {nome} deve ser uma lista [ … ]")
            return []
        return v

    def objetos(onde, v, nome):
        itens = []
        for i, x in enumerate(lista(onde, v, nome)):
            if isinstance(x, dict):
                itens.append((i, x))
            else:
                erros.append(f"{onde} › {nome}[{i}]: cada item deve ser um objeto {{ … }}")
        return itens

    def chaves(onde, d, validas):
        for k in d:
            if k not in validas:
                avisos.append(f"{onde}: campo desconhecido {k!r} (erro de digitação?); ele não aparece no site")

    def link(onde, campo, u):
        if u and not (eh_texto(u) and re.fullmatch(r"https?://\S+", u.strip())):
            erros.append(f"{onde}: {campo} precisa ser um endereço que começa com http:// ou https:// ({u!r})")

    def imagem(onde, valor, pasta):
        if not valor:
            return
        if not eh_texto(valor):
            erros.append(f"{onde}: o nome da imagem deve ser um texto")
            return
        if "/" in valor:   # caminho próprio: conferido na geração de teste
            return
        arq = imagens / pasta / valor
        if not arq.is_file():
            erros.append(f"{onde}: falta a imagem imagens/{pasta}/{valor}")
        elif arq.stat().st_size > IMAGEM_GRANDE:
            avisos.append(f"{onde}: a imagem imagens/{pasta}/{valor} tem {arq.stat().st_size / 1e6:.1f} MB; reduza para "
                          "menos de 0,5 MB (o site fica mais rápido)")

    def paragrafos_ok(onde, v, nome):
        if v is None or eh_texto(v):
            return
        if not isinstance(v, list) or not all(eh_texto(x) for x in v):
            erros.append(f"{onde}: {nome} deve ser um texto ou uma lista de textos (um por parágrafo)")

    def nome_de(x):
        return x.get("titulo") or x.get("nome") or ""

    def rotulo(arq, secao, i, x):
        n = nome_de(x)
        return f"{arq} › {secao}[{i}]" + (f" ({n[:50]}{'…' if len(n) > 50 else ''})" if n else "")

    # ---- geral.json ----
    geral = ler(conteudo / "geral.json")
    ids_grupos = []
    if geral is not None:
        if not isinstance(geral, dict):
            erros.append("geral.json: o arquivo deve ser um objeto { … }")
            geral = {}
        chaves("geral.json", geral, CHAVES_GERAL)
        paragrafos_ok("geral.json", geral.get("sobre"), "sobre")
        link("geral.json", "login_dados", geral.get("login_dados"))
        for i, gr in objetos("geral.json", geral.get("grupos"), "grupos"):
            onde = rotulo("geral.json", "grupos", i, gr)
            gid = gr.get("id", "")
            if not (eh_texto(gid) and re.fullmatch(r"[a-z0-9_]+", gid)):
                erros.append(f"{onde}: id {gid!r} inválido (use só letras minúsculas sem acento, números e _)")
            elif gid in RESERVADOS:
                erros.append(f"{onde}: o id {gid!r} é reservado; escolha outro")
            elif gid in ids_grupos:
                erros.append(f"{onde}: id {gid!r} repetido")
            else:
                ids_grupos.append(gid)
                if not (conteudo / f"{gid}.json").exists():
                    avisos.append(f"{onde}: não há conteudo/{gid}.json; a página do grupo sai como \"Em desenvolvimento.\"")
            if not gr.get("nome"):
                erros.append(f"{onde}: falta o nome do grupo")
        for i, p in objetos("geral.json", geral.get("parceiros"), "parceiros"):
            onde = rotulo("geral.json", "parceiros", i, {"nome": p.get("sigla") or p.get("nome", "")})
            if not (p.get("sigla") or p.get("nome")):
                erros.append(f"{onde}: falta a sigla ou o nome do parceiro")
            link(onde, "url", p.get("url"))
            imagem(onde, p.get("logo"), "comum/parceiros")
        for i, l in objetos("geral.json", geral.get("linkedin"), "linkedin"):
            onde = rotulo("geral.json", "linkedin", i, {"nome": l.get("rotulo", "")})
            if not l.get("rotulo"):
                avisos.append(f"{onde}: falta o rótulo (nome que aparece no botão)")
            if not l.get("url"):
                erros.append(f"{onde}: falta o endereço (url)")
            link(onde, "url", l.get("url"))
    for arq in sorted(conteudo.glob("*.json")):
        if arq.name != "geral.json" and arq.stem not in ids_grupos and geral is not None:
            avisos.append(f"{arq.name}: não é de nenhum grupo de geral.json; o arquivo não aparece no site")

    # ---- um arquivo por grupo ----
    for gid in ids_grupos:
        arq = conteudo / f"{gid}.json"
        if not arq.exists():
            continue
        nome_arq = arq.name
        d = ler(arq)
        if d is None:
            continue
        if not isinstance(d, dict):
            erros.append(f"{nome_arq}: o arquivo deve ser um objeto {{ … }}")
            continue
        chaves(nome_arq, d, CHAVES_GRUPO)
        paragrafos_ok(nome_arq, d.get("descricao"), "descricao")
        for i, x in objetos(nome_arq, d.get("expertise"), "expertise"):
            onde = rotulo(nome_arq, "expertise", i, x)
            chaves(onde, x, {"titulo", "texto"})
            if not x.get("titulo"):
                avisos.append(f"{onde}: sem título, a área de atuação não aparece")

        # pessoas: coordenação e equipe. Com a equipe fora do formato, não confere quem é membro (evita avisos em cascata)
        equipe_ok = isinstance(d.get("equipe") or [], list) and isinstance(d.get("coordenador") or {}, dict)
        membros = set()
        pessoas = []
        c = d.get("coordenador")
        if c is not None and not isinstance(c, dict):
            erros.append(f"{nome_arq} › coordenador: deve ser um objeto {{ … }} ou null")
        elif c:
            pessoas.append(("coordenador", None, c))
        pessoas += [("equipe", i, p) for i, p in objetos(nome_arq, d.get("equipe"), "equipe")]
        for secao, i, p in pessoas:
            onde = f"{nome_arq} › coordenador" if i is None else rotulo(nome_arq, secao, i, p)
            chaves(onde, p, CHAVES_PESSOA)
            if not p.get("nome"):
                if secao == "equipe":
                    avisos.append(f"{onde}: sem nome, a pessoa não aparece")
                continue
            m = pid(p)
            if m in membros:
                avisos.append(f"{onde}: id {m!r} repetido na equipe; use um id diferente para cada pessoa")
            membros.add(m)
            imagem(onde, p.get("foto"), f"{gid}/equipe")
            link(onde, "lattes", p.get("lattes"))
            link(onde, "linkedin", p.get("linkedin"))

        def autores_ok(onde, autores):
            for k, a in enumerate(lista(onde, autores, "autores")):
                if not isinstance(a, dict) or not eh_texto(a.get("nome")) or not a.get("nome"):
                    erros.append(f"{onde} › autores[{k}]: cada autor precisa de \"nome\"")
                    continue
                chaves(f"{onde} › autores[{k}]", a, {"nome", "membro"})
                if equipe_ok and a.get("membro") and a["membro"] not in membros:
                    avisos.append(f"{onde}: o autor {a['nome']!r} aponta para o membro {a['membro']!r}, que não está na "
                                  "equipe; o nome sai sem destaque")

        def doi_ok(onde, doi):
            if not doi:
                return
            if not eh_texto(doi):
                erros.append(f"{onde}: doi deve ser um texto")
            elif re.match(r"(https?://|doi\.org|doi:)", doi.strip(), re.I):
                erros.append(f"{onde}: no doi, coloque só o código (10.xxxx/...), sem https://doi.org/ ({doi!r})")
            elif not doi.strip().startswith("10."):
                avisos.append(f"{onde}: o doi {doi!r} não começa com 10. (confira)")

        def ano_ok(onde, ano):
            if ano in (None, ""):
                avisos.append(f"{onde}: falta o ano")
            elif not isinstance(ano, int):
                avisos.append(f"{onde}: o ano deve ser um número, sem aspas (ex.: 2026)")

        # produção bibliográfica
        ancoras = {}
        for secao in ("artigos", "revisao", "completos", "resumos"):
            for i, x in objetos(nome_arq, d.get(secao), secao):
                onde = rotulo(nome_arq, secao, i, x)
                chaves(onde, x, CHAVES_RESUMO if secao == "resumos" else CHAVES_TRABALHO)
                if not x.get("titulo"):
                    avisos.append(f"{onde}: sem título, o trabalho não aparece")
                    continue
                ano_ok(onde, x.get("ano"))
                autores_ok(onde, x.get("autores"))
                doi_ok(onde, x.get("doi"))
                if secao == "resumos":
                    if not x.get("evento"):
                        avisos.append(f"{onde}: falta o evento")
                    continue
                for k, l in objetos(onde, x.get("links"), "links"):
                    if not l.get("url"):
                        erros.append(f"{onde} › links[{k}]: falta o endereço (url)")
                    link(f"{onde} › links[{k}]", "url", l.get("url"))
                imagem(onde, x.get("figura"), f"{gid}/artigos")
                if x.get("idioma") not in (None, "", "en", "pt"):
                    avisos.append(f"{onde}: idioma deve ser \"en\" (Abstract) ou \"pt\" (Resumo)")
                ancora = x.get("id") or slug(x["titulo"])
                if ancora in ancoras:
                    avisos.append(f"{onde}: id {ancora!r} igual ao de {ancoras[ancora]}; use ids diferentes")
                ancoras[ancora] = onde

        # newsletter
        ids_posts = {}
        for i, p in objetos(nome_arq, d.get("postagens"), "postagens"):
            onde = rotulo(nome_arq, "postagens", i, p)
            chaves(onde, p, CHAVES_POSTAGEM)
            if not p.get("titulo"):
                avisos.append(f"{onde}: sem título, a postagem não aparece")
                continue
            try:
                datetime.strptime(p.get("data") or "", "%d/%m/%Y")
            except (TypeError, ValueError):
                erros.append(f"{onde}: a data {p.get('data')!r} não está no formato dd/mm/aaaa")
            if equipe_ok and p.get("autor") not in membros:
                avisos.append(f"{onde}: o autor {p.get('autor')!r} não é o id de ninguém da equipe; a postagem sai sem autor")
            paragrafos_ok(onde, p.get("paragrafos"), "paragrafos")
            for k, x in enumerate(lista(onde, p.get("tags"), "tags")):
                if not eh_texto(x):
                    erros.append(f"{onde} › tags[{k}]: cada tag deve ser um texto")
            for k, x in objetos(onde, p.get("prazos"), "prazos"):
                chaves(f"{onde} › prazos[{k}]", x, {"data", "texto"})
            for k, l in objetos(onde, p.get("links"), "links"):
                if not l.get("url"):
                    erros.append(f"{onde} › links[{k}]: falta o endereço (url)")
                link(f"{onde} › links[{k}]", "url", l.get("url"))
            im = p.get("imagem")
            if im is not None and not isinstance(im, dict):
                erros.append(f"{onde}: imagem deve ser um objeto {{ \"arquivo\": …, \"alt\": … }}")
            elif im:
                chaves(f"{onde} › imagem", im, {"arquivo", "largura", "altura", "alt", "credito"})
                imagem(onde, im.get("arquivo"), f"{gid}/newsletter")
                if im.get("arquivo") and not im.get("alt"):
                    avisos.append(f"{onde}: falta o texto alternativo da imagem (alt), lido por quem não enxerga a imagem")
            pid_post = p.get("id") or slug(p["titulo"])
            if pid_post in ids_posts:
                avisos.append(f"{onde}: id {pid_post!r} igual ao de {ids_posts[pid_post]}; use ids diferentes")
            ids_posts[pid_post] = onde

    # ---- geração de teste: links internos quebrados ----
    if gerar_teste and legivel and not erros:
        with tempfile.TemporaryDirectory(prefix="ia-lamce-teste-") as tmp:
            faltam = []
            try:
                gerar(Path(tmp), conteudo, imagens, problemas=faltam)
            except Exception as e:   # o gerador não deveria falhar com conteúdo conferido; se falhar, mostra o motivo
                erros.append(f"o site não pôde ser gerado: {type(e).__name__}: {e}")
            erros += [f"link quebrado: {f}" for f in faltam]
    return erros, avisos, legivel


def plural(n, um, varios):
    return f"{n} {um if n == 1 else varios}"


def mostrar_conferencia(erros, avisos):
    for e in erros:
        print("  ERRO   " + e)
    for a in avisos:
        print("  AVISO  " + a)
    if erros:
        print(f"{plural(len(erros), 'erro', 'erros')} e {plural(len(avisos), 'aviso', 'avisos')}. "
              "Corrija os erros antes de publicar.")
    elif avisos:
        print(f"Nenhum erro ({plural(len(avisos), 'aviso', 'avisos')} para conferir).")
    else:
        print("Tudo certo: nenhum erro nem aviso.")


def servir(saida, porta):
    """Mostra o site num servidor só deste computador (http://localhost:<porta>) e abre o navegador; Ctrl+C para."""
    import http.server
    import webbrowser

    class Tratador(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(saida), **kwargs)

        def end_headers(self):   # sem cache: recarregar a página mostra a última geração
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def log_message(self, *args):
            pass

    try:
        servidor = http.server.ThreadingHTTPServer(("127.0.0.1", porta), Tratador)
    except OSError:
        sys.exit(f"A porta {porta} está ocupada. Use outra, por exemplo: --servir --porta {porta + 1}")
    url = f"http://localhost:{porta}/"
    print(f"Site em {url} (só neste computador). Depois de mudar o conteúdo, rode de novo. Ctrl+C para parar.")
    webbrowser.open(url)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nParado.")
    finally:
        servidor.server_close()


def limpar_saida(saida):
    """Apaga a pasta de saída padrão (_site) antes de gerar: ela é só saída, e assim não sobra página nem imagem antiga."""
    if not saida.exists():
        return
    try:
        shutil.rmtree(saida)
    except OSError as e:
        print(f"  AVISO: não consegui limpar {saida} ({e}); arquivos antigos podem ter ficado")


def main():
    for saida in (sys.stdout, sys.stderr):   # acentos certos também quando a saída vai para arquivo ou outro programa
        if hasattr(saida, "reconfigure"):
            saida.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Gera o site IA-LAMCE a partir de conteudo/ e imagens/ e confere o conteúdo.")
    p.add_argument("--saida", default=str(RAIZ / "_site"), help="pasta de saída (padrão: _site na raiz do repositório)")
    p.add_argument("--conteudo", default=str(RAIZ / "conteudo"))
    p.add_argument("--imagens", default=str(RAIZ / "imagens"))
    p.add_argument("--verificar", action="store_true",
                   help="só confere o conteúdo, sem gravar o site; termina com erro se achar problema")
    p.add_argument("--servir", action="store_true", help="gera e abre o site no navegador (servidor só deste computador)")
    p.add_argument("--porta", type=int, default=8000, help="porta do --servir (padrão: 8000)")
    a = p.parse_args()
    print("Conferindo o conteúdo...")
    erros, avisos, legivel = verificar_conteudo(a.conteudo, a.imagens, gerar_teste=a.verificar)
    mostrar_conferencia(erros, avisos)
    if a.verificar:
        sys.exit(1 if erros else 0)
    if not legivel:
        sys.exit("O site não foi gerado: corrija os erros acima.")
    if Path(a.saida).resolve() == (RAIZ / "_site").resolve():
        limpar_saida(Path(a.saida))
    try:
        gerar(Path(a.saida), Path(a.conteudo), Path(a.imagens))
    except Exception as e:
        sys.exit(f"O site não foi gerado ({type(e).__name__}: {e}). Corrija os erros acima e rode de novo.")
    if a.servir:
        servir(Path(a.saida), a.porta)


if __name__ == "__main__":
    main()
