# Changelog

## Não lançado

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
