"""Cria (ou atualiza) admin/acessos.json, que dá ao editor do site (admin/) os acessos com senha.

Cada acesso (admin geral e um por grupo, a partir de conteudo/geral.json) recebe um usuário e uma senha. Usuário e
senha abrem uma cópia cifrada (AES-GCM, chave PBKDF2-SHA256 com 600 mil iterações) do token do GitHub que o editor usa
para salvar. O token e as senhas não ficam no repositório, só as cópias cifradas; o usuário fica só como hash.
Usuários padrão: admin_dados (admin geral), admin_rocha, admin_sismica e admin_ambiental; grupo novo: admin_<id>.
Antes de cifrar, o script confere no GitHub se o token grava no repositório.

Antes: crie o token no GitHub (Settings > Developer settings > Personal access tokens > Fine-grained tokens), só para
este repositório, com a permissão Contents: Read and write.

Uso, na raiz do repositório (no PowerShell, para o token não aparecer na tela):
    python gerador/admin_acessos.py --senhas "C:/caminho/fora/do/repositorio/senhas_editor.txt"
    python gerador/admin_acessos.py --senhas ... --papeis sismica      só refaz a senha desses acessos
    python gerador/admin_acessos.py --senhas ... --digitar             você digita as senhas (sem isso, são geradas)
    python gerador/admin_acessos.py --senhas ... --usuarios geral=coord,sismica=sis    outros nomes de usuário
O script pode ser chamado de qualquer pasta (python <repositório>/gerador/admin_acessos.py ...).

O script pede o token (cole e tecle Enter; ele não aparece), gera as senhas e grava usuários e senhas no arquivo
indicado, que precisa ficar fora do repositório. Depois, publique admin/acessos.json:
    git add admin/acessos.json; git commit -m "Acessos do editor"; git push
Quando o token vencer ou for trocado, rode de novo (as senhas mudam; repasse as novas).

Requer o pacote cryptography (pip install cryptography).
"""
import argparse
import base64
import re
import getpass
import hashlib
import json
import os
import secrets
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ITERACOES = 600_000
ALFABETO = "abcdefghjkmnpqrstuvwxyz23456789"   # sem 0/o, 1/l/i
USUARIOS = {"geral": "admin_dados", "rocha_digital": "admin_rocha", "sismica": "admin_sismica",
            "modelagem_ambiental": "admin_ambiental"}   # grupo novo: admin_<id>


def gerar_senha():
    """16 caracteres em 4 blocos (cerca de 79 bits): resiste a quem tentar adivinhar a partir de acessos.json."""
    return "-".join("".join(secrets.choice(ALFABETO) for _ in range(4)) for _ in range(4))


def hash_usuario(usuario):
    """O editor acha o acesso pelo hash do usuário (o nome não fica escrito em acessos.json)."""
    return hashlib.sha256(f"ia-lamce:{usuario}".encode("utf-8")).hexdigest()


def cifrar(token, usuario, senha, papel):
    """Cópia do token que só abre com usuário e senha (o papel entra como dado autenticado)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    sal, iv = os.urandom(16), os.urandom(12)
    chave = hashlib.pbkdf2_hmac("sha256", f"{usuario}:{senha}".encode("utf-8"), sal, ITERACOES, 32)
    dados = AESGCM(chave).encrypt(iv, token.encode("utf-8"), f"ia-lamce:{papel}".encode("utf-8"))
    b64 = lambda x: base64.b64encode(x).decode("ascii")
    return {"usuario": hash_usuario(usuario), "sal": b64(sal), "iteracoes": ITERACOES, "iv": b64(iv), "dados": b64(dados)}


def decifrar(registro, usuario, senha, papel):
    """Confere usuário e senha (usado nos testes)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    b = lambda x: base64.b64decode(x)
    chave = hashlib.pbkdf2_hmac("sha256", f"{usuario}:{senha}".encode("utf-8"), b(registro["sal"]), registro["iteracoes"], 32)
    return AESGCM(chave).decrypt(b(registro["iv"]), b(registro["dados"]), f"ia-lamce:{papel}".encode("utf-8")).decode("utf-8")


def repositorio_do_editor():
    """dono/repositório configurado no editor (admin/config.js)."""
    m = re.search(r'repositorio:\s*"([^"]+)"', (RAIZ / "admin" / "config.js").read_text(encoding="utf-8"))
    return m.group(1) if m else None


def conferir_token(token, api, repositorio):
    """Confere se o token grava no repositório criando um blob solto (objeto que não entra em nenhum commit e que o
    GitHub descarta), o mesmo tipo de objeto que o editor cria ao salvar."""
    import urllib.error
    import urllib.request
    pedido = urllib.request.Request(
        f"{api.rstrip('/')}/repos/{repositorio}/git/blobs", method="POST",
        data=json.dumps({"content": base64.b64encode("conferência do token".encode("utf-8")).decode("ascii"),
                         "encoding": "base64"}).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json",
                 "User-Agent": "ia-lamce-admin-acessos"})
    try:
        with urllib.request.urlopen(pedido, timeout=30):
            print(f"Token conferido: grava em {repositorio}.")
    except urllib.error.HTTPError as e:
        try:
            detalhe = json.loads(e.read().decode("utf-8")).get("message", "")
        except (ValueError, OSError):
            detalhe = ""
        resposta = f"o GitHub respondeu {e.code}" + (f": {detalhe}" if detalhe else "")
        if e.code == 401:
            sys.exit(f"O GitHub recusou o token, que está errado ou vencido ({resposta}). Nada foi gravado.")
        if e.code in (403, 404):
            sys.exit(f"O token não grava em {repositorio} ({resposta}). Na página do token, confira: Repository access = "
                     f"Only select repositories, com {repositorio.split('/')[1]}; Permissions > Contents = Read and write. "
                     "Nada foi gravado.")
        print(f"Aviso: não deu para conferir o token (GitHub respondeu {e.code}); seguindo assim mesmo.")
    except OSError as e:
        print(f"Aviso: não deu para conferir o token ({e}); seguindo assim mesmo.")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Cria admin/acessos.json (senhas do editor do site).")
    p.add_argument("--senhas", required=True, help="arquivo, fora do repositório, onde as senhas são gravadas")
    p.add_argument("--papeis", help="só estes acessos, separados por vírgula (os demais continuam como estão)")
    p.add_argument("--digitar", action="store_true", help="digitar as senhas (no mínimo 12 caracteres) em vez de gerá-las")
    p.add_argument("--usuarios", help="nomes de usuário, como geral=coord,sismica=sis (padrão: admin_dados, admin_rocha, "
                   "admin_sismica, admin_ambiental; grupo novo: admin_<id>)")
    p.add_argument("--token-arquivo", help="lê o token de um arquivo (testes); sem isso, o token é pedido sem aparecer")
    p.add_argument("--conteudo", default=str(RAIZ / "conteudo"), help=argparse.SUPPRESS)
    p.add_argument("--saida", default=str(RAIZ / "admin" / "acessos.json"), help=argparse.SUPPRESS)
    p.add_argument("--api", default="https://api.github.com", help=argparse.SUPPRESS)
    a = p.parse_args()

    try:
        import cryptography  # noqa: F401
    except ImportError:
        sys.exit("Falta o pacote cryptography. Instale com: pip install cryptography")

    senhas = Path(a.senhas).expanduser().resolve()
    if senhas == RAIZ or RAIZ in senhas.parents:
        sys.exit(f"O arquivo de senhas precisa ficar fora do repositório ({RAIZ}).")

    geral = json.loads((Path(a.conteudo) / "geral.json").read_text(encoding="utf-8"))
    todos = {"geral": "Admin geral"}
    todos.update({g["id"]: f'Admin {g.get("nome") or g["id"]}' for g in geral.get("grupos", []) if g.get("id")})
    escolhidos = [x.strip() for x in a.papeis.split(",")] if a.papeis else list(todos)
    desconhecidos = [x for x in escolhidos if x not in todos]
    if desconhecidos:
        sys.exit(f"Acesso desconhecido: {', '.join(desconhecidos)}. Opções: {', '.join(todos)}")
    usuarios = {papel: USUARIOS.get(papel, f"admin_{papel}") for papel in todos}
    for par in (a.usuarios.split(",") if a.usuarios else []):
        papel, _, nome = par.partition("=")
        if papel.strip() not in todos:
            sys.exit(f"--usuarios: acesso desconhecido {papel.strip()!r}. Opções: {', '.join(todos)}")
        usuarios[papel.strip()] = nome.strip().lower()
    for papel in escolhidos:
        if not re.fullmatch(r"[a-z0-9._-]{3,40}", usuarios[papel]):
            sys.exit(f"Usuário inválido para {todos[papel]}: {usuarios[papel]!r} (3 a 40 letras sem acento, números, . _ -)")
    if len({usuarios[x] for x in escolhidos}) < len(escolhidos):
        sys.exit("Cada acesso precisa de um usuário diferente.")

    if a.token_arquivo:
        token = Path(a.token_arquivo).read_text(encoding="utf-8").strip()
    else:
        token = getpass.getpass("Cole o token do GitHub e tecle Enter (ele não aparece na tela): ").strip()
    if not token:
        sys.exit("Token vazio; nada foi gravado.")
    if not token.startswith(("github_pat_", "ghp_")) and not a.token_arquivo:
        print("Aviso: o token não começa com github_pat_ (token fine-grained do GitHub). Confira se colou o token certo.")
    repositorio = repositorio_do_editor()
    if repositorio:
        conferir_token(token, a.api, repositorio)

    saida = Path(a.saida)
    atual = json.loads(saida.read_text(encoding="utf-8")) if saida.exists() else {}
    papeis = {k: v for k, v in atual.get("papeis", {}).items() if k in todos and "usuario" in v}   # sem usuário: formato antigo
    repetido = {v["usuario"] for k, v in papeis.items() if k not in escolhidos} & {hash_usuario(usuarios[x]) for x in escolhidos}
    if repetido:
        sys.exit("Um dos usuários já é de outro acesso; escolha outro nome com --usuarios.")
    novas = {}
    for papel in escolhidos:
        if a.digitar:
            while True:
                s = getpass.getpass(f"Senha para {todos[papel]} (não aparece): ").strip()
                if len(s) < 12:
                    print("Use pelo menos 12 caracteres.")
                elif getpass.getpass("Repita a senha: ").strip() != s:
                    print("As senhas não conferem.")
                else:
                    break
        else:
            s = gerar_senha()
        registro = cifrar(token, usuarios[papel], s, papel)
        assert decifrar(registro, usuarios[papel], s, papel) == token
        papeis[papel] = {"nome": todos[papel], **registro}
        novas[papel] = (usuarios[papel], s)
    ordem = list(todos)
    papeis = dict(sorted(papeis.items(), key=lambda kv: ordem.index(kv[0])))
    for k in papeis:
        papeis[k]["nome"] = todos[k]   # nome atualizado, se o grupo mudou de nome
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(json.dumps({"versao": 2, "papeis": papeis}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
                     newline="\n")

    senhas.parent.mkdir(parents=True, exist_ok=True)
    with open(senhas, "a", encoding="utf-8") as f:
        f.write(f"\n# Editor do site IA-LAMCE ({RAIZ.name}) - senhas de {datetime.now():%d/%m/%Y %H:%M}\n")
        f.write("# Cada usuário e senha valem para o acesso indicado; os anteriores (se houver) deixaram de valer.\n")
        for papel, (u, s) in novas.items():
            f.write(f"{todos[papel]}: usuário {u}, senha {s}\n")
    print(f"Gravado: {saida} ({len(papeis)} acessos)")
    print(f"Senhas {'digitadas' if a.digitar else 'geradas'} para: {', '.join(todos[x] for x in novas)}")
    print(f"Usuários e senhas estão em: {senhas}")
    if saida.resolve() == (RAIZ / "admin" / "acessos.json").resolve():
        print("Agora publique admin/acessos.json:  git add admin/acessos.json; git commit -m \"Acessos do editor\"; git push")


if __name__ == "__main__":
    main()
