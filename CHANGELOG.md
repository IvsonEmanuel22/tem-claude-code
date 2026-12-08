# Changelog

## v0.3.0-beta (pré-lançamento)

Novo visual: uma faixa só, acima da caixa de mensagem, no lugar da faixa de alerta e do painel.

- **Faixa única em dois andares**, sempre visível: a Cobra Fumando, um ícone de status (✓, ?, ampulheta, seta para baixo, girando), a frase do momento e, no andar 2, **eficiência A–E** e anéis finos de conversa, cache (minutos que faltam), 5h e semana, mais o modelo.
- **A frase acompanha o Claude** (`session.state` e a ferramenta em uso): "Lendo arquivos…", "Editando…", "Rodando um comando…", "Esperando seu OK". Com aviso, o número que importa vem em destaque ("relê **180 mil tokens**").
- **Botão "usar /clear"**: põe o comando na caixa de mensagem para você conferir e enviar com Enter. Se a caixa já tem texto, copia em vez de apagar. Depois aparece "✓ … envie quando quiser" por 3 s; depois do `/clear`, "✓ Tudo limpo de novo." com faíscas em volta da cobra.
- **Eficiência A–E**: a mesma gravidade 0–7 que escolhe o aviso (A e B verdes, C amarelo, D laranja, E vermelho). Não avalia as respostas: mostra o quanto a conversa gasta bem a cota. A expandida lista os sinais que pesaram.
- **Três tamanhos** (mínima, normal, expandida ▾); o –/+ fica salvo entre sessões. **`/tem-painel` agora abre a faixa expandida**; o painel separado saiu.
- **Responsiva** pela largura da coluna do chat: rótulos encurtam, depois viram só anel + número (o nome aparece ao passar o mouse), o chip do modelo sobe, a frase quebra linha e, bem estreita, a faixa vira a mínima sozinha, ainda com a cor do alerta.
- **Expandida**: porquê do aviso, quando cada limite renova (horário do app), sinais da eficiência, últimas respostas e fatos da sessão (branch, duração, ferramentas usadas, nota de continuidade). Não mostra "tokens economizados": o TEM não mede economia.
- **Cobra Fumando**: arte do projeto, em três resoluções (100% / 150% / 200%+) para ficar nítida; respira, fuma conforme o estado, treme uma vez no vermelho, mostra três pontinhos enquanto pensa e se inclina para o lado do mouse. Só CSS (transform e opacity), sem gastar tokens; "reduzir movimento" do sistema e `/tem faixa animacoes off` deixam ela parada. Nove poses, que acompanham o que o Claude faz: sentinela, trabalhando, lendo (lupa), editando (máquina de escrever), subagentes (caixa de munição), escrevendo a resposta (lápis e bloco), esperando seu OK (sentinela com um balão "?"), alerta (boca aberta, fumaça densa) e concluído (depois do `/clear`). Pose sem arte volta sozinha para a mais próxima.
- **Novos comandos** `/tem faixa animacoes on|off`, `/tem faixa tamanho minima|normal` e `/tem faixa aviso <opus|compact|topic|broken|week|cold> on|off` (no lugar do antigo "fechar"); `/tem status` mostra essas opções.

Correção:
- `config.json`: gravar uma opção num terceiro nível (`faixa.avisos.week`) apagava as outras do mesmo nível. O merge agora é recursivo.

Para atualizar: `git pull` e rode `python src/scripts/tem.py install` de novo, num terminal fora do Claude Code. Conversas já abertas só mostram a faixa nova depois de sair do app por completo e abrir de novo.

## v0.2.2-beta (2026-12-08)

- Leitura automática e condicional da nota de continuidade: ao abrir uma conversa nova ou depois do `/clear`, o Claude recebe uma linha (~40 tokens) dizendo que existe `STATE.md` na raiz do projeto e/ou a nota automática (`docs/tem/STATE-auto.md`), e há quanto tempo foi salva. Ele só lê o arquivo se o pedido continuar o trabalho anterior; perguntas soltas não gastam nada a mais. Nota com mais de 7 dias vem marcada como possivelmente desatualizada.
- O hook só consulta a data do arquivo, sem ler o conteúdo: ~80 ms antes, ~82 ms depois (Windows). Sem nota, nada é acrescentado.
- Uma conversa nova (não só o `/clear`) agora também aponta a nota automática.
- Painel: a dica de trocar para o Sonnet diz que a conversa nova já lê a nota sozinha, em vez de pedir para você mandar ler o `STATE.md`.

Para atualizar: `git pull` e rode `python src/scripts/tem.py install` de novo, num terminal fora do Claude Code.

## v0.2.1-beta (2026-12-07)

- Hooks mais leves: o tempo antes de cada mensagem caiu de ~129 ms para ~75 ms, medido num Windows com uma conversa sintética de 80 MB.
- A demora ao reabrir uma conversa grande é quase toda do app: nas medições (`claude -p`, não o app desktop), o TEM somou cerca de 0,2 s.

- Documentação: conversas abertas antes da instalação só mostram o indicador depois de sair do app por completo e abrir de novo.

## v0.2.0-beta (2026-12-07)

Novo:
- Nota automática de onde você parou (`docs/tem/STATE-auto.md`), sem gastar tokens.
- Proteção de pausa cara: segura uma mensagem na volta a uma conversa grande; reenviar passa.
- Subagentes de busca simples vão para um modelo mais barato.
- Painel mostra há quanto tempo a nota foi salva.
- Cada recurso pode ser desligado com `tem.py hook <nome> off`.

Correções:
- Mais formatos de segredo mascarados (antes, o token de `Authorization: Bearer` podia aparecer em saídas e notas).

Para atualizar: `git pull` e rode `python src/scripts/tem.py install` de novo, num terminal fora do Claude Code.

Não validado no uso real dentro do app. Testado só no Windows.

## v0.1.0-beta (2026-12-07)

Primeira versão pública, para testes.

- Indicador no app desktop: linha de status, faixa de alerta com botão de copiar, toast no vermelho e painel (`/tem-painel`).
- Hooks: contrato curto no início da sessão, recomendação em conversas grandes, foco no `/compact` e telemetria local.
- Skill `/tem`, com `/tem setup` para auditar a configuração.
- Instalador com dry-run, backup do `settings.json` e desinstalação.

Limitações: testado só no Windows; parte da interface ainda não foi validada no uso real; nenhuma economia percentual comprovada.
