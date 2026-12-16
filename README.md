# Site IA-LAMCE

Site dos grupos de pesquisa em inteligência artificial do LAMCE (COPPE/UFRJ): **Sobre nós** e uma página por grupo
(Rocha Digital, Sísmica e Modelagem ambiental), cada uma com Sobre o grupo, Equipe e Newsletter.

Publicado em <https://luancvieira.github.io/site_rocha/>. O GitHub gera e publica o site a cada alteração neste
repositório (workflow [`publicar.yml`](.github/workflows/publicar.yml)).

## Onde fica cada coisa

| Pasta | O que tem |
| --- | --- |
| `conteudo/geral.json` | título, Sobre nós, grupos (nome e resumo), parceiros e LinkedIn do rodapé, link do login dos dados |
| `conteudo/<grupo>.json` | página do grupo: descrição, áreas de atuação, coordenação, equipe, produção bibliográfica e newsletter |
| `imagens/<grupo>/` | `equipe/` (fotos), `artigos/` (figuras) e `newsletter/` (imagens das postagens) |
| `imagens/comum/` | `parceiros/` (logos) e `modelo/` (imagens provisórias) |
| `admin/` | editor pelo navegador (`…/site_rocha/admin/`) |
| `gerador/site_gerar.py` | gera as páginas (HTML estático) a partir de `conteudo/` e `imagens/` |
| `gerador/admin_acessos.py` | cria `admin/acessos.json` (usuários e senhas do editor) |

## Como editar

**Pelo editor (recomendado).** No site, clique em **Login** e escolha o acesso: *Admin geral* (Sobre nós, grupos e
rodapé) ou o admin de um grupo (página do grupo). Depois de salvar, o site é atualizado em 1 a 2 minutos. Cada
salvamento é um commit neste repositório, com o nome do acesso na mensagem; dá para ver e desfazer pelo histórico.

**À mão.** Edite os arquivos de `conteudo/` (JSON) e `imagens/` e faça o commit. Nos textos corridos (descrição,
Sobre nós, áreas de atuação, parágrafos e créditos), `**negrito**`, `*itálico*` e `[texto](https://link)` viram formatação.
Para ver o resultado no computador:

```
python gerador/site_gerar.py        # gera em _site/ (abra _site/index.html)
```

O gerador só usa a biblioteca padrão do Python (3.8 ou mais novo).

## Configuração do editor (uma vez)

O editor funciona sem servidor: o usuário e a senha de cada acesso abrem uma cópia cifrada, guardada em
`admin/acessos.json`, de um token do GitHub que grava neste repositório. O token e as senhas não ficam no repositório.
O usuário define o acesso: `admin_dados` (admin geral), `admin_rocha`, `admin_sismica` e `admin_ambiental`; um grupo
novo recebe `admin_<id do grupo>`. Para outros nomes, use `--usuarios geral=coordenacao,sismica=sis`, por exemplo.

1. **Pages pelo workflow:** Settings → Pages → Build and deployment → Source: **GitHub Actions**.
2. **Token:** Settings da conta → Developer settings → Personal access tokens → Fine-grained tokens → Generate new
   token. Em *Repository access*, escolha **Only select repositories** → `site_rocha`. Em *Permissions*, dê
   **Contents: Read and write**. Copie o token (ele não deve ir para nenhum arquivo nem mensagem).
3. **Usuários e senhas:** na raiz do repositório, no PowerShell (requer `pip install cryptography`):

   ```
   python gerador/admin_acessos.py --senhas "C:/caminho/fora/do/repositorio/senhas_editor.txt"
   ```

   Cole o token quando o script pedir. Ele gera uma senha para cada acesso, grava usuários e senhas no arquivo
   indicado e cria `admin/acessos.json`. Publique este arquivo (`git add admin/acessos.json`, commit e push) e repasse
   cada usuário e senha a quem cuida da parte correspondente.

Quando o token vencer, ou para trocar as senhas, crie outro token e rode o script de novo. Para trocar só a senha de
um acesso, use `--papeis sismica`, por exemplo. Grupo novo criado pelo admin geral: traga a alteração
(`git pull`) e rode o script com `--papeis <id do grupo>` para criar o usuário e a senha do admin dele.

**Limitação:** sem servidor, a separação entre os acessos existe só na interface. Todos os logins abrem o mesmo
token, que pode alterar o repositório inteiro. Repasse os logins só a pessoas de confiança e troque as senhas quando
alguém sair da equipe. Com o servidor do LAMCE, o próprio servidor vai conferir o login e gravar os arquivos; o editor
continua o mesmo e só o trecho `Repositorio` de `admin/admin.js` muda.

## Versão completa (uso interno)

Uma versão completa do site, para uso interno do grupo Rocha Digital, é gerada fora deste repositório a partir deste
mesmo conteúdo (função `gerar` de `gerador/site_gerar.py`, com o parâmetro `completo`). Nada dela é publicado aqui.
