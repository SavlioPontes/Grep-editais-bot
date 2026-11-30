# Grep Editais

Monitor pessoal de editais, bolsas, chamadas públicas, concursos e outras oportunidades.
Python 3.10+ · SQLite · HTTPX · BeautifulSoup · Telegram Bot API.

## Instalação e atualização (Windows)

Se você já possui o Grep-editais-bot, faça uma cópia de segurança de `data/editais.db`
com o programa parado. Extraia o ZIP **na raiz do projeto existente**, substituindo
os arquivos de código. O pacote não contém banco real nem `.env`; não apague os seus.
A migração automática acrescenta colunas e tabelas ao banco anterior.

```powershell
# Se já estiver no ambiente virtual, pule as duas primeiras linhas.
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python main.py --fonte ufc --sem-telegram
python main.py --listar
```

Depois de verificar a UFC, execute a coleta geral:

```powershell
python main.py --sem-telegram
```

A primeira coleta bem-sucedida **de cada fonte** cria um histórico silencioso.
Nas próximas coletas, novas URLs e mudanças em títulos/datas/situação da fonte
criam eventos. `--sem-telegram` não descarta eventos; apenas não envia naquele ciclo.

## Telegram

1. Crie um bot exclusivo no @BotFather (`/newbot`) e guarde o token.
2. Abra o bot e envie `/start`.
3. Obtenha o ID da conversa através de `getUpdates` da Bot API oficial. No PowerShell:

```powershell
$token = Read-Host 'Token do bot'
(Invoke-RestMethod "https://api.telegram.org/bot$token/getUpdates").result | ForEach-Object { $_.message.chat.id }
Remove-Variable token
```

Faça isso antes de iniciar o modo `--bot`. Use o ID correspondente à sua conversa.
Não compartilhe o token nem o conteúdo do `.env`. Copie `.env.example` para `.env`
(apenas se ainda não existir) e preencha:

```dotenv
TELEGRAM_BOT_TOKEN=seu_token
TELEGRAM_CHAT_ID=seu_chat_id
```

```powershell
python main.py --testar-telegram
python main.py --watch
```

Em outro terminal, no mesmo projeto e ambiente virtual, execute:

```powershell
python main.py --bot
```

O primeiro processo coleta e envia alertas; o segundo responde aos comandos. Apenas
mensagens provenientes do `TELEGRAM_CHAT_ID` configurado são atendidas. Não rode
mais de uma instância de cada modo, nem reutilize um token que já tenha outro
processo de polling ou webhook ativo.

### Interface interativa do Telegram

Envie `/start` para abrir o teclado rápido e o menu principal. Os botões abaixo das
mensagens atualizam a própria tela, evitando várias mensagens para uma mesma consulta.
O botão Menu do Telegram também recebe a lista de comandos automaticamente.

- **Explorar:** meus interesses, todas as oportunidades, inscrições abertas, tag ou fonte.
- **Preferências:** seleção de várias tags por grupo, fontes, situação, combinação E/OU,
  pausa de alertas e recebimento de atualizações. Alterações são salvas imediatamente
  no SQLite e lidas pelo monitor no próximo ciclo de notificações.
- **Fontes:** setor, último sucesso de coleta, link para o portal e oportunidades da fonte.
- **Status:** contagens por situação e fontes habilitadas (não é um teste de conectividade).
- **Detalhes:** título destacado, fonte, datas, tags, trecho disponível e link oficial.

Comandos: `/start`, `/menu`, `/editais`, `/filtros`, `/tags`, `/fontes`, `/status`,
`/ajuda`. Consultas simples com `/editais bolsa` também funcionam. Consultas digitadas
com várias tags exibem os quatro primeiros resultados (a contagem total é exibida);
a navegação visual normal possui paginação. Consultar não altera preferências.

O projeto usa teclados e menus nativos, sem Mini App ou servidor HTTPS. Continua
restrito ao chat configurado no `.env`. Não é necessário configurar botões no BotFather.

## Preferências e fontes

Edite `config/settings.json`:

- `fontes_ativas`: códigos das fontes a coletar (as oito estão habilitadas inicialmente).
- `intervalo_minutos`: intervalo entre o fim de uma coleta e o início da seguinte (60).
- `limite_por_fonte`: máximo de 35 entradas da primeira página por ciclo.
- `intervalo_detalhes_horas`: atualização de detalhes a cada 24 h.
- `pausa_requisicoes_segundos`: pausa de 0,5 s antes de cada requisição.
- `ler_pdf`: leitura de PDFs diretamente vinculados (até 12 MiB e 12 páginas).
- `notificar_atualizacoes`: envia mudanças no título/prazo/situação, não qualquer alteração textual.
- `max_notificacoes_por_ciclo`: 15 por ciclo.

Filtros iniciais: qualquer tag entre bolsa, extensão, pesquisa, inovação, tecnologia,
estágio, concurso público, chamada pública e monitoria. Todas as instituições são
aceitas. Editais encerrados e publicações identificadas como resultados são
excluídos das notificações; oportunidades de prazo incerto permanecem elegíveis.
Os filtros do JSON são padrões iniciais. Depois de salvar preferências pelo Telegram, elas passam a prevalecer para aquele chat. Use Restaurar padrões para voltar ao JSON. O monitor lê essas preferências a cada ciclo de notificações. A seleção de fontes do Telegram limita alertas, mas não interrompe a coleta global. Listas vazias não impõem restrições.

```json
{
  "instituicoes": ["UFC", "CNPq", "FUNCAP"],
  "tags_qualquer": ["bolsa", "extensao", "tecnologia"],
  "tags_todas": [],
  "tags_excluir": ["pos-graduacao"],
  "situacoes": ["aberto", "futuro", "indeterminado"],
  "ignorar_resultados": true
}
```

`tags_qualquer`: pelo menos uma; `tags_todas`: todas; `tags_excluir`: nenhuma.
Listas vazias não impõem restrições. Os grupos são combinados por AND.
O arquivo `config/tags.json` reúne 28 regras de classificação, com palavras-chave
normalizadas sem acentos. Novas tags serão cadastradas na próxima execução.
As oportunidades recolhidas são reclassificadas a cada coleta; registros fora das
listagens mantêm suas tags antigas. Excluir uma regra do JSON não apaga sua linha
histórica da tabela `tags`.

| Código | Fonte | Formato |
|---|---|---|
| ufc | https://ufcinforma.ufc.br/pt/marcador/editais | cards de notícias |
| prex | https://prex.ufc.br/pt/novos-editais/editais/ | links de editais |
| prograd | https://prograd.ufc.br/pt/category/editais-e-resultados/ | posts WordPress |
| prppg | https://prppg.ufc.br/pt/editais/ | tabela de editais |
| prae | https://prae.ufc.br/pt/category/editais-e-resultados/ | posts WordPress |
| ccv | https://ccv.ufc.br/concursos/em-andamento/ | lista de concursos |
| cnpq | https://www.gov.br/cnpq/pt-br/chamadas/Busca_abertas | chamadas abertas |
| funcap | https://montenegro.funcap.ce.gov.br/sugba/editais-site-wordpress/ | títulos e PDFs |

Os adaptadores estão implementados e testados com HTML simulado. A UFC conserva
os seletores do scraper anterior. Os sete novos adaptadores exigem validação nos
sites reais: o ambiente de desenvolvimento não tinha saída HTTP para esses sites.
Se um seletor não reconhecer itens, o programa registra uma falha e não considera
a fonte inicializada. As demais fontes continuam normalmente.

## Consultas locais

```powershell
python main.py --listar --tag bolsa
python main.py --listar --tag bolsa --tag extensao
python main.py --listar --instituicao UFC --situacao aberto
python main.py --listar --meus-filtros
python main.py --fonte cnpq --sem-telegram
python main.py --fonte prex --fonte funcap --sem-telegram
```

`--fonte` restringe a coleta, não o envio de eventos existentes. Para testar sem
enviar mensagens, combine com `--sem-telegram`.

## J7 Prime / Termux

Use uma versão atual do Termux (por exemplo, F-Droid/GitHub). Depois de copiar o
projeto para o armazenamento interno do Termux (`~/Grep-editais-bot`):

```bash
pkg update
pkg install python tmux
cd ~/Grep-editais-bot
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py --fonte ufc --sem-telegram
```

Configure `.env` no aparelho ou transfira-o por SSH de modo seguro. Inicie duas
sessões tmux, uma para cada processo:

```bash
termux-wake-lock
tmux new -s grep-editais
source .venv/bin/activate
python main.py --watch
```

Desanexe com `Ctrl+B`, depois `D`. Em seguida:

```bash
tmux new -s grep-comandos
source .venv/bin/activate
python main.py --bot
```

Desanexe novamente. Para voltar: `tmux attach -t grep-editais` ou
`tmux attach -t grep-comandos`. Desative a otimização de bateria do Termux se o
Android estiver encerrando o processo. `tmux` não garante execução após reboot,
nem protege contra encerramento pelo Android. Boot automático não está incluído.

## Limitações e decisões

- O programa identifica oportunidades por URL exata (sem fragmentos comuns), não
  por equivalência semântica. O mesmo edital em portais diferentes pode gerar duas
  entradas. CCV usa identificador local derivado do texto para diferenciar itens
  que compartilham o portal; o link público é a listagem original.
- A classificação é heurística, não uma confirmação de elegibilidade. As áreas e
  públicos também usam trechos do corpo; tipo usa apenas título/rótulo.
- Datas são extraídas de frases relativas a inscrições/submissões. Sem ano explícito,
  usa-se a data de publicação e a data mais próxima dentro de 120 dias; sem publicação
  confiável, não se inventa o ano. Datas conflitantes são indeterminadas. O prazo final
  é inclusivo, em America/Fortaleza, mas o horário exato não é tratado. Sem início
  confirmado, o edital fica indeterminado mesmo que o fim seja conhecido e futuro.
  Confira sempre o edital e suas retificações.
- PDFs escaneados, OCR, anexos PDF internos de notícias, Drive/JS dinâmico, tabelas
  complexas e paginação completa não estão cobertos. PRPPG ignora linhas marcadas
  como encerradas na listagem; ausência de uma publicação não significa encerramento.
- A primeira coleta de cada fonte é silenciosa. As oportunidades inicialmente
  importadas permanecem consultáveis. Eventos de novas coletas ficam no banco até
  serem enviados; alterar filtros pode tornar eventos antigos elegíveis.
- O Telegram confirma envio antes de registrar a notificação. Falhas são tentadas
  no próximo ciclo. Uma queda no intervalo entre envio e gravação pode gerar repetição;
  não é garantia de exatamente uma entrega. Use apenas um monitor.
- O bot suporta um único chat configurado; não é um serviço multiusuário.
- Banco local real, token e chat ID não estão incluídos. Não houve teste com o seu
  token nem com seu dispositivo. Use `--testar-telegram` após configurar.

## Testes

```bash
python -m unittest discover -s tests -v
```

Testes: classificação, prazos, formatos de oito fontes, HTML de detalhes,
falhas de coleta, primeira coleta silenciosa, duplicatas, versões, filtros,
reenvio simulado do Telegram e ciclo de ponta a ponta com MockTransport.
Migração também verificada separadamente em cópia do esquema anterior.
