# Site IA-LAMCE

Site dos grupos de pesquisa em inteligência artificial do LAMCE (COPPE/UFRJ), com as abas **Sobre nós** (com as
linhas de pesquisa: Rocha Digital, Geofísica e Modelagem ambiental), **Equipe**, **Produções bibliográficas**,
**Projetos**, **Dados** e **Newsletter**.

Este repositório guarda o conteúdo (textos e imagens) e o gerador. O site é HTML estático: o gerador monta as páginas,
que abrem com duplo clique em `index.html`, sem Python nem servidor.

Publicado em <https://luancvieira.github.io/site_rocha/>. A cada envio ao ramo `main`, o GitHub confere o conteúdo e,
se estiver tudo certo, gera e publica o site em 1 a 2 minutos ([`publicar.yml`](.github/workflows/publicar.yml)).

## Atualizar o site (resumo)

```
git pull                                     # 1. traz a versão mais recente
                                             # 2. edite conteudo/*.json e ponha as imagens novas em imagens/
python gerador/site_gerar.py --verificar     # 3. confere o conteúdo
python gerador/site_gerar.py --servir        # 4. mostra o site no navegador (Ctrl+C para parar)
git add -A                                   # 5. envia a alteração (o GitHub confere de novo e publica)
git commit -m "Novo artigo: título curto"
git push
```

Os passos estão detalhados abaixo. Quem preferir não usar a linha de comando pode fazer o 1 e o 5 pelo
[GitHub Desktop](https://desktop.github.com/) (*Fetch/Pull origin*, *Commit*, *Push origin*) e rodar só os dois testes.

## Primeira vez

1. **Python 3.8 ou mais novo** ([python.org](https://www.python.org/downloads/)). No Windows, marque *Add python.exe
   to PATH* na instalação. O gerador usa só a biblioteca padrão; não há nada para instalar com `pip`. Se o comando
   `python` não for reconhecido no Windows, use `py`.
2. **Git** ([git-scm.com](https://git-scm.com/downloads)) ou o GitHub Desktop.
3. **Acesso:** para enviar alterações, sua conta do GitHub precisa ser colaboradora do repositório. Peça a quem o
   administra para incluí-la em *Settings → Collaborators*.
4. **Cópia no computador:**

   ```
   git clone https://github.com/luancvieira/site_rocha.git
   cd site_rocha
   ```

5. **Editor de texto:** qualquer um serve; o [VS Code](https://code.visualstudio.com/) marca erros de JSON enquanto
   você digita.

Os comandos deste README rodam na pasta `site_rocha` (a raiz do repositório).

## Passo a passo

1. **Traga a versão mais recente:** `git pull`. Assim você não edita uma versão velha.
2. **Edite** os arquivos de `conteudo/` e ponha as imagens novas na pasta certa de `imagens/` (ver
   [O que fica em cada arquivo](#o-que-fica-em-cada-arquivo) e os [exemplos](#exemplos-para-copiar)).
3. **Confira:** `python gerador/site_gerar.py --verificar`. Corrija os **erros**. Os **avisos** não impedem o site,
   mas confira cada um.
4. **Veja o resultado:** `python gerador/site_gerar.py --servir` abre o site em `http://localhost:8000`. Depois de
   mudar algo, pare (Ctrl+C), rode de novo e recarregue a página.
5. **Envie:** `git add -A`, `git commit -m "o que mudou"` e `git push`. Se o `git push` recusar porque alguém enviou
   antes, rode `git pull` e depois `git push` de novo.

A cada envio, o GitHub roda o mesmo teste e, no ramo `main`, publica o site em 1 a 2 minutos
([`publicar.yml`](.github/workflows/publicar.yml)). Se o commit aparecer com um **X vermelho**, o site publicado não
mudou: abra a aba **Actions** do repositório para ver o que corrigir.

## Opções de teste

| Comando | O que faz |
| --- | --- |
| `python gerador/site_gerar.py --verificar` | Só confere, sem gravar nada: JSON válido, campos com nome errado, datas (dd/mm/aaaa), anos, endereços (http/https), DOIs, imagens que faltam ou muito grandes, autores e membros da equipe, ids repetidos. Gera o site numa pasta temporária e procura links quebrados. Termina com erro se achar problema. |
| `python gerador/site_gerar.py --servir` | Confere, gera o site em `_site/` e abre o navegador em `http://localhost:8000`, só neste computador. Ctrl+C para parar. Com a porta ocupada: `--servir --porta 8001`. |
| `python gerador/site_gerar.py` | Confere e gera o site em `_site/`. Abra `_site/index.html` com duplo clique. |

A pasta `_site/` não vai para o repositório: ela é refeita a cada geração.

## O que fica em cada arquivo

Um arquivo por aba. Se um deles faltar ou estiver vazio, a aba aparece como "Em desenvolvimento.".

| Pasta ou arquivo | O que tem |
| --- | --- |
| `conteudo/geral.json` | Título e descrição do site, texto de Sobre nós, parceiros e LinkedIn do rodapé, endereço do cartão de login |
| `conteudo/linhas.json` | Linhas de pesquisa (em Sobre nós): imagem, resumo, descrição e áreas de atuação de cada linha |
| `conteudo/equipe.json` | Equipe: coordenação e membros |
| `conteudo/producoes.json` | Produções bibliográficas: artigos, artigos sob revisão, trabalhos completos e resumos |
| `conteudo/projetos.json` | Projetos |
| `conteudo/dados.json` | Dados: conjuntos de dados públicos, códigos dos artigos e aplicações de visualização |
| `conteudo/newsletter.json` | Newsletter: postagens |
| `imagens/` | Uma pasta por tipo: `linhas/`, `equipe/`, `producoes/`, `dados/`, `newsletter/`, `parceiros/` e `modelo/` (foto padrão de quem ainda não tem foto) |
| `gerador/site_gerar.py` | Gera o site e faz os testes; o estilo e as cores (modo claro e escuro) também ficam nele |
| `.github/workflows/publicar.yml` | Teste a cada envio e publicação no GitHub Pages (ramo `main`) |

**`conteudo/geral.json`**

| Chave | O que é |
| --- | --- |
| `titulo`, `descricao` | Nome do site e descrição curta (usada pelos buscadores) |
| `sobre` | Parágrafos de Sobre nós (uma lista, um texto por parágrafo). Abaixo deles, a aba mostra as linhas de pesquisa (`linhas.json`) |
| `parceiros` | Rodapé: `{"sigla", "nome", "url", "logo"}`. O logo fica em `imagens/parceiros/`. Com `"destaque": true`, o parceiro vai para a primeira linha |
| `linkedin` | Rodapé: `{"rotulo", "url"}` |
| `login_dados` | Endereço para onde leva o cartão *Dados Rocha Digital* da página de Login (a plataforma do LAMCE). Vazio: no site completo, o cartão abre o login das abas de dados |

**Os outros arquivos**

| Arquivo › chave | Onde aparece |
| --- | --- |
| `linhas.json` › `linhas` | Sobre nós › Linhas de pesquisa, na ordem do arquivo: as imagens trocam sozinhas e, ao clicar, aparecem a descrição e as áreas de atuação da linha |
| `equipe.json` › `coordenador` | Equipe, em primeiro lugar. Mesmo formato de um membro, mais `papel` (padrão: "Coordenador") |
| `equipe.json` › `equipe` | Equipe, em ordem alfabética (automática) |
| `producoes.json` › `artigos` | Artigos em periódicos |
| `producoes.json` › `revisao` | Artigos sob revisão de pares (mesmo formato de `artigos`) |
| `producoes.json` › `completos` | Trabalhos em congressos › Trabalhos completos (mesmo formato de `artigos`) |
| `producoes.json` › `resumos` | Trabalhos em congressos › Resumos apresentados |
| `projetos.json` › `projetos` | Projetos: em andamento (sem ano de fim) e concluídos, do mais novo para o mais antigo (automático), com filtro por tipo |
| `dados.json` › `conjuntos` | Dados › Dados públicos para pesquisa |
| `dados.json` › `codigos` | Dados › Códigos desenvolvidos nos artigos (na ordem dos artigos, do mais novo para o mais antigo) |
| `dados.json` › `aplicacoes` | Dados › Aplicações para visualização de resultados de artigos (mesma ordem) |
| `newsletter.json` › `postagens` | Newsletter |

Trabalhos, resumos, conjuntos de dados e postagens aparecem sempre do mais novo para o mais antigo, pela `data`
(dd/mm/aaaa: a data de publicação; nos congressos, o primeiro dia do evento) ou, sem ela, pelo `ano`. A ordem no
arquivo não importa: só desempata itens com a mesma data.

**Formatação:** nos textos corridos (Sobre nós, resumo e descrição das linhas, áreas de atuação, parágrafos das
postagens e créditos), `**negrito**`, `*itálico*` e `[texto](https://link)` viram formatação. Nomes, títulos, bios,
abstracts e as descrições de projetos e de dados saem como estão.

## Exemplos para copiar

Cole o exemplo dentro da lista certa (`[ … ]`), separado dos outros itens por vírgula, e troque os valores. Campos sem
uso podem ser apagados ou ficar vazios (`""`).

**Artigo** (em `artigos` de `producoes.json`; o mesmo formato vale para `revisao` e `completos`):

```json
{
  "id": "nome_curto_2026",
  "ano": 2026,
  "data": "15/04/2026",
  "titulo": "Título do artigo",
  "autores": [
    {"nome": "Nome Completo da Pessoa", "membro": "id_da_pessoa"},
    {"nome": "Coautor de fora da equipe"}
  ],
  "veiculo": "Nome do periódico, v. 10, art. 5",
  "doi": "10.1234/exemplo.2026.001",
  "links": [{"rotulo": "Código (GitHub)", "url": "https://github.com/usuario/repositorio"}],
  "figura": "nome_curto_2026_fig1.jpg",
  "credito": "Fig. 1 de Sobrenome et al. (2026), Nome do periódico.",
  "abstract": "Texto do abstract.",
  "idioma": "en"
}
```

- `membro` liga o autor a alguém da equipe (o `id` da pessoa): o nome sai em negrito, com o cartão da pessoa ao passar
  o mouse.
- `data`: data de publicação (dd/mm/aaaa), usada só para ordenar; o site mostra o `ano`.
- `doi`: só o código (`10.…`), sem `https://doi.org/`. O título vira link para o DOI.
- `figura`: arquivo em `imagens/producoes/`. Sem figura, o cartão usa a largura toda.
- `idioma`: `"en"` mostra o texto como *Abstract*; `"pt"`, como *Resumo*.

**Resumo apresentado em congresso** (em `resumos` de `producoes.json`):

```json
{
  "ano": 2026,
  "autores": [{"nome": "SOBRENOME, N.", "membro": "id_da_pessoa"}, {"nome": "OUTRO, A."}],
  "titulo": "Título do resumo",
  "evento": "Nome do evento (SIGLA 2026)",
  "doi": ""
}
```

**Projeto** (em `projetos` de `projetos.json`):

```json
{
  "inicio": 2026,
  "fim": null,
  "tipo": "Pesquisa",
  "titulo": "Título do projeto",
  "descricao": "Descrição do projeto."
}
```

- `fim`: o ano de fim, sem aspas; `null` enquanto o projeto está em andamento.
- `tipo`: `"Pesquisa"`, `"Desenvolvimento"` ou `"Ensino"` (vira um botão do filtro).

**Conjunto de dados** (em `conjuntos` de `dados.json`):

```json
{
  "id": "nome_curto",
  "ano": 2026,
  "data": "01/03/2026",
  "titulo": "Título do conjunto de dados",
  "autores": [{"nome": "Nome Completo da Pessoa", "membro": "id_da_pessoa"}, {"nome": "Outra Pessoa"}],
  "repositorio": "Zenodo",
  "licenca": "CC BY 4.0",
  "doi": "10.1234/zenodo.000000",
  "url": "https://zenodo.org/records/000000",
  "artigo": "nome_curto_2026",
  "figura": "nome_curto.jpg",
  "credito": "Origem da figura.",
  "descricao": ["Primeiro parágrafo.", "Segundo parágrafo."],
  "idioma": "en"
}
```

- `url`: a página dos dados, aberta pelo título e pelo botão *Acessar os dados*. Sem `url`, os dois levam ao DOI.
- `artigo`: o `id` de um artigo de `producoes.json`; aparece o botão *Artigo relacionado*.
- `figura`: arquivo em `imagens/dados/`, ou `producoes/<arquivo>` para usar a figura de um artigo.

**Código ou aplicação** (em `codigos` ou em `aplicacoes` de `dados.json`):

```json
{
  "id": "codigo_nome_curto",
  "titulo": "usuario/repositorio",
  "descricao": "Uma ou duas frases sobre o código ou a aplicação.",
  "url": "https://github.com/usuario/repositorio",
  "artigo": "nome_curto_2026"
}
```

- `url`: o repositório (botão *Ver o código*) ou o endereço da aplicação (botão *Abrir a aplicação*).
- `artigo`: o `id` do artigo de `producoes.json`; o cartão mostra o título dele e o botão *Artigo relacionado*, e a
  ordem segue a data do artigo.

**Membro da equipe** (em `equipe` de `equipe.json`; a foto vai para `imagens/equipe/`):

```json
{
  "id": "fulana",
  "nome": "Fulana de Tal",
  "foto": "fulana.jpg",
  "bio": "Uma ou duas frases sobre a pessoa.",
  "lattes": "http://lattes.cnpq.br/0000000000000000",
  "linkedin": "https://www.linkedin.com/in/fulana/"
}
```

O `id` é o que os autores (`membro`) e as postagens (`autor`) usam. Sem foto, aparece a foto padrão.

**Postagem da newsletter** (em `postagens` de `newsletter.json`; a imagem vai para `imagens/newsletter/`):

```json
{
  "id": "evento-2027",
  "data": "16/12/2026",
  "autor": "id_da_pessoa",
  "tags": ["Eventos"],
  "titulo": "Título da postagem",
  "imagem": {"arquivo": "foto_evento.jpg", "alt": "O que a imagem mostra", "credito": "Foto: Fulana de Tal."},
  "paragrafos": ["Primeiro parágrafo, com **negrito** e [link](https://exemplo.org).", "Segundo parágrafo."],
  "prazos": [{"data": "11/01/2027", "texto": "Fim da submissão de resumos"}],
  "links": [{"rotulo": "Site oficial", "url": "https://exemplo.org"}]
}
```

- `autor`: o `id` de alguém da equipe, que aparece no fim da postagem com foto e bio.
- `alt`: descrição da imagem para quem não a vê (leitores de tela).
- `prazos` aparece como "Datas importantes"; pode ficar de fora.

**Linha de pesquisa** (em `linhas` de `linhas.json`; a imagem vai para `imagens/linhas/`):

```json
{
  "id": "nova_linha",
  "nome": "Nova linha",
  "resumo": "Uma frase sobre a linha (aparece sobre a imagem).",
  "imagem": "nova_linha.jpg",
  "alt": "O que a imagem mostra",
  "credito": "Origem da imagem.",
  "descricao": ["Primeiro parágrafo.", "Segundo parágrafo."],
  "areas": [{"titulo": "Área de atuação", "texto": "Uma ou duas frases."}]
}
```

- `id`: só letras minúsculas sem acento, números e `_`. O link direto para a linha é `index.html?aba=sobre&secao=<id>`.
- `imagem`: de preferência larga (16:9 ou mais), com cerca de 1600 px de largura.
- Sem `descricao` ou sem `areas`, a parte aparece como "Em desenvolvimento.".

## Imagens

- Nome do arquivo sem espaços nem acentos (por exemplo, `tipm_2025_fig5.jpg`).
- Fotos da equipe quadradas (por exemplo, 400 × 400 px), em JPG.
- Figuras, imagens das linhas e das postagens em JPG ou PNG, com até cerca de 1600 px de largura e 0,5 MB. O teste
  avisa acima de 1 MB.
- Largura e altura são lidas do próprio arquivo; não é preciso informar.
- Uma imagem que deixou de ser usada pode ser apagada da pasta (`git rm imagens/…`).

## Erros comuns no JSON

- Os itens de uma lista são separados por vírgula; depois do último, não há vírgula.
- Textos vão entre aspas duplas (`"…"`). Aspas dentro do texto: `\"`.
- Não há quebra de linha dentro de um texto: cada parágrafo é um item da lista.
- Números (`ano`, `inicio`, `fim`) vão sem aspas; a `data` é um texto (`"15/04/2026"`).
- Salve em UTF-8 (o padrão do VS Code e do Bloco de Notas atual).

O `--verificar` mostra a linha e a coluna do erro.

## Desfazer uma alteração

- Antes do commit: `git restore conteudo/producoes.json` volta o arquivo à última versão enviada.
- Depois do envio: `git log --oneline` mostra os commits. `git revert <código>` seguido de `git push` desfaz um deles.

## Publicação no GitHub Pages (configuração, uma vez)

Em *Settings → Pages → Build and deployment*, a opção *Source* deve ser **GitHub Actions**. Com *Deploy from a
branch*, o GitHub mostra este README no lugar do site, porque o site é gerado e não fica pronto no repositório. No
plano gratuito do GitHub, o Pages só funciona com o repositório público; com o repositório privado, é preciso um plano
pago (Pro, Team ou Enterprise), e o site publicado continua aberto a todos.

## Site final (servidor do LAMCE)

O site publicado no GitHub Pages não tem as abas de dados. O site que vai para o servidor do LAMCE é a versão
completa: o mesmo conteúdo deste repositório mais as abas de dados do Rocha Digital, que ficam só no computador de quem
cuida delas e não vêm para o GitHub. Depois do envio (`git push`), essa pessoa traz a versão nova (`git pull`) e gera o
site completo com o script dela, que chama a função `gerar` de `gerador/site_gerar.py` com o parâmetro `completo`. O
envio ao servidor (por FTP) será definido depois.

## Login dos dados (para o TI do LAMCE)

O cartão *Dados Rocha Digital* leva à plataforma do LAMCE (`login_dados` em `conteudo/geral.json`). Na versão
completa, as abas de dados abrem pelos links diretos (`index.html?aba=<aba>` ou `index.html?login=dados`), que pedem o
login. Esse login fica num arquivo à parte, `login/login.js`, para poder ser trocado pelo login do servidor sem mexer
no resto do site. O `index.html` só usa estas funções de `window.IA_LAMCE_LOGIN`:

| Função | O que faz |
| --- | --- |
| `ativo()` | `Promise<boolean>`: a pessoa já entrou? |
| `entrar(usuario, senha)` | `Promise<boolean>`: confere usuário e senha |
| `sair()` | `Promise`: encerra a sessão |
| `irParaLogin(aba)` | Opcional: leva a uma página de login própria em vez da janela do site |

Se o arquivo faltar, der erro ou não responder, o resto do site funciona, só sem as abas de dados. Gerar o site de
novo não sobrescreve um `login/login.js` trocado (sem a primeira linha do login padrão). O login padrão só confere no
navegador; no servidor, a pasta das abas de dados deve ser protegida pelo próprio servidor. O LEIAME que acompanha a
versão completa traz os detalhes.
