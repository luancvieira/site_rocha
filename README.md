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
| `imagens/comum/` | `parceiros/` (logos) e `modelo/` (foto padrão de quem ainda não tem foto) |
| `admin/` | editor pelo navegador (`…/site_rocha/admin/`); o login dele fica à parte, em `admin/login.js` |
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

**Modo claro e escuro.** O botão ao lado do Login alterna os dois modos (sem escolha, vale o do sistema; a escolha fica
guardada no navegador). As cores ficam em variáveis CSS: `TEMA_CSS` em `gerador/site_gerar.py` e o topo de
`admin/admin.css`.

## O que acontece quando um admin salva

1. **Login** (`admin/login.js`): usuário e senha abrem, no navegador, a cópia cifrada do token do GitHub guardada em
   `admin/acessos.json`. O token fica só na memória da página.
2. **Edição:** o editor lê `conteudo/<página>.json` pela API do GitHub e mostra o formulário.
3. **Salvar e publicar:** o editor confere se ninguém salvou a mesma página nesse meio-tempo, reduz as imagens novas
   no navegador e grava num único commit o JSON, as imagens novas e a remoção das imagens que deixaram de ser usadas.
4. **Publicação:** o commit dispara o [`publicar.yml`](.github/workflows/publicar.yml), que roda o gerador e publica
   no GitHub Pages em 1 a 2 minutos. O editor acompanha `publicado.json` e mostra "Site atualizado ✓".
5. **Histórico:** cada salvamento é um commit, com o nome do acesso na mensagem, e pode ser desfeito.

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
alguém sair da equipe.

## Login à parte (para o TI do LAMCE)

O login fica em arquivos separados, para poder ser trocado (pelo login do servidor do LAMCE, por exemplo) sem mexer no
resto do site. Se um deles faltar ou der erro, o resto continua funcionando; só aquele login fica indisponível.

**Editor: `admin/login.js`.** O editor (`admin/admin.js`) só usa estas duas funções de `window.IA_LAMCE_EDITOR_LOGIN`:

| Função | O que faz |
| --- | --- |
| `iniciar()` | Prepara o login e devolve `Promise<{papel: nome}>` com os acessos que existem (`geral` = Admin geral; os demais, ids de grupo). Pode devolver `{}`. Se o login não puder funcionar, lança `Error(mensagem)`. |
| `entrar(usuario, senha)` | Devolve `Promise<{papel, nome, credencial}>` ou lança `Error(mensagem)` se não conferir. `credencial` é o que o objeto `Repositorio` usa para ler e gravar (hoje, o token do GitHub). |

O `login.js` atual abre o token guardado em `admin/acessos.json` (ver acima). Com um servidor, `entrar` pode chamar o
serviço do servidor (`fetch("/api/login", …)`) e devolver o acesso da pessoa. Se o servidor também passar a gravar os
arquivos, troque ainda o objeto `Repositorio` de `admin/admin.js`; as telas do editor continuam as mesmas. Se o login
chamar outro endereço, inclua-o em `connect-src` no `Content-Security-Policy` de `admin/index.html`.

**Dados (versão completa): `login/login.js`.** Na versão completa, com abas restritas, o login dos dados também fica
à parte, em `login/login.js` (`escrever_login` em `gerador/site_gerar.py`). O `index.html` só usa
`window.IA_LAMCE_LOGIN`: `ativo()`, `entrar(usuario, senha)`, `sair()` e, opcional, `irParaLogin(aba)`. Gerar o site
de novo não sobrescreve um `login/login.js` trocado (sem a primeira linha do login padrão).

## Servidor próprio (LAMCE)

Para o site ficar no LAMCE e ser atualizado lá, o servidor faz o papel do GitHub:

- **Hospedagem:** servidor web (nginx ou Apache, com HTTPS) servindo a pasta gerada.
- **Login de verdade:** usuários e senhas no servidor (só o hash), com sessão. A cada gravação, o servidor confere o
  acesso: o admin de um grupo grava só `conteudo/<grupo>.json` e `imagens/<grupo>/`; o admin geral grava tudo. O token
  do GitHub e `admin/acessos.json` deixam de ser necessários.
- **API pequena** (em Python, por exemplo) para ler e gravar o conteúdo e receber imagens (conferindo tipo e tamanho).
- **Regerar:** depois de cada gravação, rodar `python3 gerador/site_gerar.py` numa pasta nova e trocar a publicada.
- **Histórico e backup:** manter este repositório no servidor e fazer um commit a cada gravação (pode continuar
  enviando ao GitHub).
- Sem banco de dados: o conteúdo continua em JSON. No editor, mudam só `admin/login.js` (login) e o objeto
  `Repositorio` de `admin/admin.js` (leitura e gravação).

Caminho intermediário: o servidor só hospeda e copia a versão publicada no GitHub quando ela muda (`git pull` e o
gerador, de tempos em tempos ou por webhook); a edição continua pelo editor atual.

## Versão completa (uso interno)

Uma versão completa do site, para uso interno do grupo Rocha Digital, é gerada fora deste repositório a partir deste
mesmo conteúdo (função `gerar` de `gerador/site_gerar.py`, com o parâmetro `completo`). Nada dela é publicado aqui.
