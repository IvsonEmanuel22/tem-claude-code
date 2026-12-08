# Changelog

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
