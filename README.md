# TEM · Token Efficiency Manager

![status](https://img.shields.io/badge/status-beta-orange)
![versão](https://img.shields.io/badge/vers%C3%A3o-v0.3.0--beta-blue)
![licença](https://img.shields.io/badge/licen%C3%A7a-MIT-green)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![plataforma](https://img.shields.io/badge/testado%20em-Windows-lightgrey)

**Um assistente de hábitos para a cota do seu Claude Pro/Max durar mais no Claude Code: ele mostra o que está custando agora e diz o que fazer.**

Nunca executa `/clear`, `/compact` nem `/model` por você, e nunca troca o modelo da sua conversa. Duas coisas ele faz sozinho, e dá para desligar: **segura uma mensagem** na volta de uma pausa cara e manda **subagentes de busca simples** a um modelo mais barato. [English summary ↓](#english)

> Projeto independente, feito por um usuário. **Não é oficial nem endossado pela Anthropic.**

<p>
  <img src="docs/images/v030-normal-claro.png" alt="Faixa do TEM no tema claro: a Cobra Fumando, Editando…, eficiência A 100 e os anéis de conversa, cache, 5h e semana" width="100%">
  <img src="docs/images/v030-aviso-escuro.png" alt="A faixa no vermelho, tema escuro: A cobra vai fumar! Cache expirou: a próxima mensagem relê 180 mil tokens, botão usar /clear" width="100%">
</p>

<sub>As imagens são da prévia do visual (HTML gerado a partir do mesmo desenho do mod), imitando o estilo do app; não são capturas de tela, e mostram um desenho anterior: a posição dos botões, o modelo e a área expandida mudaram. A aparência final é a do app.</sub>

## O que ele faz

### 1. Indicador no app desktop (não gasta tokens)

- **Uma faixa só, acima da caixa de mensagem**, sempre visível, em dois andares:
  - andar 1: a **Cobra Fumando**, o ícone de status (✓ tudo certo · ? esperando seu OK · ampulheta cache esfriando · seta para baixo eficiência caindo · girando enquanto trabalha), a frase do momento ("Lendo arquivos…", "Editando…", ou o aviso, com o número que importa em destaque) e o botão **usar /clear** (põe o comando na caixa de mensagem; você confere e envia com Enter; o TEM nunca executa nada sozinho);
  - andar 2: **eficiência A–E** · anéis de **conversa** · **cache** (minutos que faltam) · **5h** · **semana** · o modelo. O que cada medidor significa e quando renova está na faixa expandida.
- **Três tamanhos:** mínima (uma linha), normal e expandida (▼, com as explicações), pelos ícones no canto superior direito. O tamanho mínimo ou normal fica salvo entre sessões. `/tem-painel` abre a faixa já expandida.
- **Responsiva:** se ajusta à largura da coluna do chat (tela dividida, painéis abertos, zoom): rótulos encurtam, a frase quebra linha e, bem estreita, ela vira a mínima sozinha, ainda com a cor do alerta.
- **Aviso rápido (toast)** só quando o alerta fica vermelho.
- **Eficiência A–E** vem da mesma gravidade que escolhe o aviso. Ela **não avalia as respostas do Claude**: mostra o quanto a conversa está gastando bem a sua cota.
- A cobra solta fumaça e muda de pose com o que o Claude faz: lupa ao ler, máquina de escrever ao editar, caixa de munição com subagentes, lápis ao escrever a resposta, balão "?" esperando seu OK, boca aberta no vermelho. Tudo em CSS, sem gastar tokens. Com "reduzir movimento" do sistema (no Windows, animações desligadas) ou `/tem faixa animacoes off`, ela fica parada, com a fumaça desenhada.

### 2. Alertas (um por vez, do mais caro ao menos caro)

| Cor | Quando | O que ele sugere |
|---|---|---|
| 🔴 | Conversa com 150 mil tokens ou mais e o cache expirou | `/clear` antes de continuar |
| 🟡 | A mesma conversa, parada há 55 min ou mais (cache quase expirando) | `/clear` |
| 🔴 | 90% ou mais do limite semanal | Guardar o Opus para o difícil |
| 🟡 | Conversa com 250 mil tokens ou mais | `/compact` dizendo o que manter, ou `/clear` se mudou de assunto |
| 🟡 | O cache foi refeito por troca de modelo ou de ferramentas no meio | Trocar antes de começar |
| 🟡 | 75% ou mais do limite semanal | Guardar o Opus para o difícil |
| 🟡 | Opus em uso sem trabalho pesado recente | `/model sonnet` (agora, se a conversa é pequena; senão, na próxima) |

Na faixa expandida (▼), o porquê do aviso, quando cada limite renova, os sinais que pesaram na eficiência e fatos da sessão (branch, duração, ferramentas usadas, nota de continuidade):

<img src="docs/images/v030-expandida-claro.png" alt="Faixa expandida: O Sonnet basta aqui, quando cada limite renova e por que a eficiência está B" width="100%">

Tema escuro: [normal](docs/images/v030-normal-escuro.png) · [aviso](docs/images/v030-aviso-escuro.png) · [expandida](docs/images/v030-expandida-escuro.png).

### 3. Três proteções automáticas

- **Nota de onde você parou:** `docs/tem/STATE-auto.md` no projeto, feita por script, sem gastar tokens. Traz o próximo passo que você escreveu, os últimos pedidos, arquivos alterados, commits e decisões. Ao abrir uma conversa nova (ou depois do `/clear`), o Claude é avisado em uma linha de que a nota existe e de quando foi salva, e só a lê se o seu pedido continuar o trabalho anterior; se você mantém um `STATE.md` na raiz do projeto, ele vem primeiro. Não precisa pedir "leia a nota".
- **Proteção de pausa cara:** se você volta depois de 55 minutos ou mais a uma conversa com 150 mil tokens ou mais, a mensagem é segurada uma vez, sem gastar tokens, com as opções. Reenviar a mesma mensagem passa.
- **Subagentes mais baratos:** buscas e leituras simples feitas por subagentes vão para Haiku ou Sonnet, com um aviso de uma linha. Não mexe se um modelo foi pedido, se o agente é seu, se `CLAUDE_CODE_SUBAGENT_MODEL` está definido, nem sobe de modelo. A escolha é por palavras-chave: pode errar, e a qualidade no modelo menor não foi medida.

### 4. Hooks em Python

| Hook | O que faz | Custo de contexto |
|---|---|---|
| `SessionStart` | Entrega ao Claude um contrato curto: economizar sem cortar raciocínio, testes ou segurança. Se houver nota de continuidade, avisa onde está, sem ler o conteúdo | ~200 tokens por sessão, +~40 com nota |
| `UserPromptSubmit` | Ao passar de 250 mil e de 450 mil tokens, pede ao Claude que termine a resposta recomendando `/clear` ou `/compact <o que manter>` | uma linha, uma vez por limite |
| `PreCompact` | Orienta o resumo do `/compact` (o foco que você digitar vem primeiro) | instruções curtas |
| `Stop` | Grava no seu computador os números de uso de cada resposta e atualiza a nota | zero |
| `UserPromptSubmit` | Segura a mensagem na volta de uma pausa cara | zero |
| `SessionEnd` | Atualiza a nota antes de um `/clear` | zero |
| `PreToolUse` | Escolhe um modelo mais barato para subagentes simples | zero |

### 5. Skill `/tem`

- `/tem setup` audita sua configuração (modelo padrão, modelo dos subagentes, servidores MCP sem uso, tamanho do `CLAUDE.md`, compact automático) e propõe mudanças, uma de cada vez. **Quem aplica é você.**
- Em tarefas grandes, o Claude pode ler módulos curtos de boas práticas (arquivos, comandos, delegação, contexto, notas do projeto), no máximo dois por vez.

## Por que funciona

O TEM não comprime texto nem reescreve o histórico. Ele lembra você, na hora certa, de hábitos que têm base em documentação oficial ou em medições de terceiros:

| Hábito | Base |
|---|---|
| `/clear` entre assuntos sem relação: a conversa inteira é relida a cada mensagem | [Anthropic: custos](https://code.claude.com/docs/en/costs) · [Chroma: context rot](https://research.trychroma.com/context-rot) |
| Depois de uma pausa longa com conversa grande, recomeçar com `/clear` em vez de retomar | [Anthropic: prompt caching](https://code.claude.com/docs/en/prompt-caching) · [medições independentes](https://github.com/inevolin/claude-code-usage-analysis) (poucas repetições, cache de 5 min) |
| Não trocar de modelo nem de ferramentas no meio da sessão | [Anthropic: prompt caching](https://code.claude.com/docs/en/prompt-caching) |
| Sonnet na rotina, Opus no difícil | [Anthropic: configuração de modelo](https://code.claude.com/docs/en/model-config) · [preços](https://platform.claude.com/docs/en/about-claude/pricing) |
| Cuidado com subagentes: cada um tem modelo, contexto e cache próprios | [Anthropic: multiagente](https://www.anthropic.com/engineering/multi-agent-research-system) |
| Não compactar cedo demais, nem confiar em "compressores" de saída: menos tokens não é o mesmo que menos custo | [arXiv 2607.12161](https://arxiv.org/abs/2607.12161) · [compilação de estudos](https://cc.bruniaux.com/token-savings/) · [benchmark de compressão](https://github.com/daseinlabs/code-compression-bench) |

**Sendo honesto:** não prometemos porcentagem nenhuma. Os testes A/B feitos neste projeto **não comprovaram economia**, e a variação natural entre execuções é grande. O resultado depende de você seguir os hábitos, e o efeito no uso real ainda está sendo medido. A Anthropic também não publica como a cota dos planos é calculada.

## Requisitos

- Claude Code com plano Pro ou Max. O indicador usa **mods**, um recurso recente: mantenha o app atualizado (testado com a versão 2.1.335).
- O indicador foi feito para a **aba Code do app desktop**. No terminal ele não foi testado.
- Python 3.10 ou mais novo no `PATH` (testado com 3.11 e 3.13).
- Git.
- **Windows:** testado. **macOS e Linux: não testados** (use `python3` no lugar de `python`; [conte como foi](../../issues)).

### Estado do beta

Os testes automatizados passam no Windows e o instalador foi testado em uma pasta descartável. Ainda **não foram validados no uso real**: o desenho da faixa dentro do app (tamanhos, larguras, animações e a nitidez da cobra em 100/125/150%), o botão que põe o comando na caixa de mensagem, a mensagem segurada na tela do app, a nota num `/clear` de verdade, `/tem setup` ao vivo, o foco do `/compact` no `PreCompact` e a instalação no `~/.claude` de uso diário. É exatamente aí que o seu teste ajuda.

## Instalação

Rode os comandos num **terminal comum** (PowerShell), **fora do Claude Code**. De dentro de uma sessão, o instalador se recusa a rodar, de propósito.

```powershell
git clone https://github.com/IvsonEmanuel22/tem-claude-code.git
```

```powershell
cd tem-claude-code
```

Veja o plano antes. Este comando não grava nada:

```powershell
python src/scripts/tem.py install --dry-run
```

Se concordar, instale (ele pede confirmação):

```powershell
python src/scripts/tem.py install
```

Depois, **saia do app por completo** (não basta fechar a janela: use também o ícone perto do relógio, se houver) e abra de novo. Conversas que já estavam abertas só ganham o indicador depois disso. Para conferir:

```powershell
python src/scripts/tem.py doctor
```

Em uma linha, no PowerShell:

```powershell
git clone https://github.com/IvsonEmanuel22/tem-claude-code.git; cd tem-claude-code; python src/scripts/tem.py install
```

**Atualizar:** `git pull` na pasta e rode o `install` de novo. Não apague a pasta clonada: o `doctor` a usa para comparar.

### Desinstalar

```powershell
python src/scripts/tem.py uninstall
```

Remove os hooks, o indicador e a skill. Suas métricas e os backups ficam; para apagar os dados (os backups continuam), use `uninstall --purge`.

### O que ele altera

- Cria `~/.claude/skills/tem/` (cópia de `src/`).
- Cria `~/.claude/tem/` (configuração do TEM, métricas, estado e backups).
- Em `~/.claude/settings.json`, **depois de fazer backup**: adiciona 6 hooks e a pasta do indicador em `env.CLAUDE_CODE_PLUGIN_DIRS`. O resto do arquivo é preservado.
- **Em cada projeto onde você usa o Claude Code**, cria `docs/tem/` com a nota automática e um `.gitignore` que a mantém fora dos commits (se a pasta já tiver um `.gitignore`, acrescenta uma linha). Não grava na sua pasta de usuário. Em tarefas longas, o Claude também pode guardar notas ali.

### O que ele nunca altera sozinho

O modelo da sua conversa e o modelo padrão, permissões, servidores MCP, `CLAUDE.md`, outros plugins, skills e hooks. A troca automática vale só para cada chamada de subagente simples. A única forma de mudar o modelo padrão ou o dos subagentes pelo TEM é você rodar `tem.py apply`, num terminal, e confirmar.

### Privacidade

- **Tudo local. O TEM não faz nenhuma chamada de rede** e não envia dados a ninguém.
- As métricas guardam números de uso, nomes de ferramentas, identificador da sessão e o nome da pasta do projeto, **não** o texto das conversas.
- **A nota automática copia trechos dos seus pedidos** para dentro do projeto. Formatos comuns de chaves e senhas são mascarados e arquivos com cara de segredo são omitidos, mas **nenhum filtro pega tudo** (uma senha solta numa frase pode passar). Não escreva segredos nas mensagens, ou desligue: `hook auto_note off`.
- `/tem setup` lê a sua configuração e conta chamadas de MCP nos históricos locais. O que ele mostra na conversa vai para o Claude como qualquer outra saída de comando.

## Uso

O dia a dia é só olhar a faixa. Quando ela trouxer um aviso, clique em **usar /…**: o comando vai para a caixa de mensagem e você envia com Enter, se concordar. Se a caixa já tiver texto, ele é copiado em vez disso.

| Dentro do Claude Code | Efeito |
|---|---|
| `/tem-painel` | Abre a faixa já expandida (detalhes) |
| `/tem setup` | Auditoria da configuração |
| `/tem status` | O que está ligado |
| `/tem report` | Uso dos últimos 7 dias (`--days N`) |
| `/tem off` · `/tem on` | Pausa e reativa os hooks e a skill (o indicador continua; para tirá-lo, desinstale) |
| `/tem module <nome> off` | Desliga um módulo (`files`, `commands`, `delegation`, `context`, `docs`) |
| `/tem faixa animacoes off` · `on` | Deixa a cobra parada na pose sentinela |
| `/tem faixa tamanho minima` · `normal` | Tamanho com que a faixa abre (o –/+ também lembra) |
| `/tem faixa aviso <nome> off` · `on` | Silencia um tipo de aviso: `opus`, `compact`, `topic`, `broken`, `week`, `cold` |

| No terminal, na pasta clonada | Efeito |
|---|---|
| `python src/scripts/tem.py status` · `doctor` | Estado e verificação da instalação |
| `python src/scripts/tem.py audit` | A mesma auditoria do `/tem setup` |
| `python src/scripts/tem.py apply model sonnet` | Define o modelo padrão (mostra, faz backup, pede confirmação) |
| `python src/scripts/tem.py apply subagent-model sonnet` | Define o modelo dos subagentes |
| `python src/scripts/tem.py hook <nome> off` | Desliga um hook |
| `python src/scripts/tem.py report-mode silent\|threshold\|always` | Quando mostrar avisos dos hooks |

Desligamento de emergência dos hooks: variável de ambiente `TEM_OFF=1`.

Exemplos de alertas:

```text
● A memória rápida expirou    continuar relê tudo e gasta muito mais   [Copiar /clear]
● A conversa ficou grande     cada mensagem relê tudo                  [Copiar /compact…]
● O Sonnet basta aqui         só mensagens e leituras: troque agora    [Copiar /model sonnet]
🟢 Tudo certo · Sonnet 5.5 · conversa 126 mil · semana 4%
```

## Perguntas frequentes

**Ele gasta a minha cota?** O indicador não gasta tokens. Os hooks e a skill acrescentam pouco texto ao contexto (veja a tabela acima).

**Ele vai limpar minha conversa sozinho?** Não. Ele só recomenda.

**`/clear` apaga meu trabalho?** Não apaga arquivos. Mas a conversa recomeça sem lembrar do que foi dito: antes, garanta que decisões e próximos passos importantes estejam em algum arquivo. A nota automática ajuda, mas é um resumo mecânico e pode estar incompleta.

**O que a proteção de pausa faz?** Se a última resposta foi há 55 minutos ou mais e a conversa tem 150 mil tokens ou mais, ela segura a sua mensagem uma vez e explica: continuar relê a conversa inteira. Para continuar, envie a mesma mensagem de novo; para começar leve, use `/clear`. Comandos com `/` e avisos automáticos não são segurados. Se você roda `claude -p --resume` em scripts, desligue-a, porque não há quem reenvie.

**Posso desligar cada recurso?** Sim, num terminal fora do Claude Code, com `python src/scripts/tem.py hook <nome> off` (e `on` para religar):

| Nome | O que desliga |
|---|---|
| `auto_note` | Nota de onde você parou |
| `cold_guard` | Proteção de pausa cara |
| `subagent_model` | Troca de modelo dos subagentes |
| `user_prompt_submit` | Recomendação em conversas grandes |
| `pre_compact` | Foco no resumo do `/compact` |
| `session_start` | Contrato curto no início da sessão |
| `stop_telemetry` | Métricas locais |

`/tem off` pausa todos os hooks (as métricas continuam, para comparação). O indicador só sai com a desinstalação.

**Quanto eu vou economizar?** Não sabemos. Veja [Por que funciona](#por-que-funciona).

**Não apareceu nada no app.** Feche e abra o Claude Code, comece uma sessão nova, rode `doctor` e confira se o app está atualizado. Se continuar, [abra uma issue](../../issues).

**O indicador aparece nas conversas novas, mas não nas antigas.** O indicador é carregado quando o processo da conversa começa. Uma conversa que já estava aberta antes da instalação (ou de uma atualização que mude a pasta do indicador) continua no processo antigo, mesmo que você clique nela de novo; os hooks, ao contrário, passam a valer nela. Termine o que estiver rodando, saia do app por completo e abra de novo: ao reabrir, a conversa antiga carrega o indicador. O histórico não se perde.

**Preciso do app desktop?** Para o indicador, é o caminho testado. Os hooks e a skill são do Claude Code, mas no terminal o conjunto não foi testado.

**Os limites podem ser mudados?** Os dos hooks estão em `context_warn_tokens`, em `~/.claude/tem/config.json`. Os do indicador, em `src/mod/hooks/rules.ts` (edite e reinstale).

## Roadmap

- [x] **v0.1:** indicador, alertas, hooks e `/tem setup`.
- [x] **v0.2:** nota automática, proteção de pausa cara e subagentes mais baratos.
- [x] **v0.3:** faixa única com a Cobra Fumando, eficiência A–E, anéis, responsiva.
- [ ] Cobra: arte própria para "esperando seu OK" (continência) e uma figura pequena nova para a faixa mínima e o toast.
- [ ] Validar tudo no uso real, com os relatos de quem testar.
- [ ] Validar no macOS e no Linux.
- [ ] Medir o efeito no uso real.

## Contribuir

Testou? Conte o que viu, mesmo que seja "não entendi o alerta". Veja [CONTRIBUTING.md](CONTRIBUTING.md) e as [issues](../../issues).

```powershell
python -m unittest discover -s tests
```

```powershell
claude plugin test src/mod
```

## Licença

[MIT](LICENSE) © IvsonEmanuel22

"Claude" e "Claude Code" são marcas da Anthropic. Este projeto não é afiliado a ela.

---

## English

**TEM (Token Efficiency Manager)** is a beta habit assistant that helps your Claude Pro/Max quota last longer in Claude Code. It shows what is costing you right now (one responsive band above the prompt in the desktop app's Code tab, with the "Cobra Fumando" mascot, an A–E efficiency grade that rates quota use, not answer quality, and rings for context, cache, 5h and week; `/tem-painel` opens it expanded), adds small Python hooks, and a `/tem` skill (`/tem setup` audits your configuration). It never runs `/clear`, `/compact` or `/model` for you: its "use /clear" button only puts the command in the message box for you to send. Three things are automatic and can be turned off: a local "where you stopped" note (it copies excerpts of your requests into `docs/tem/` in each project, git-ignored), holding one message when you resume a large conversation after a long pause, and routing simple search subagents to a cheaper model. Everything stays on your machine, with no network calls.

**The interface is in Brazilian Portuguese.** No savings percentage is promised: the project's own A/B tests did not prove savings. Tested on Windows only.

Install, from a terminal outside Claude Code (Python 3.10+):

```bash
git clone https://github.com/IvsonEmanuel22/tem-claude-code.git
cd tem-claude-code
python src/scripts/tem.py install --dry-run
python src/scripts/tem.py install
```

Uninstall with `python src/scripts/tem.py uninstall`. Independent project, not affiliated with or endorsed by Anthropic. MIT license.
