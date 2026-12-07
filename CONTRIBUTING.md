# Como contribuir

Obrigado por testar. Relatos curtos já ajudam muito.

## Relatar um problema ou sugerir algo

Abra uma [issue](../../issues/new/choose). Inclua o sistema, a versão do Claude Code e a saída de `python src/scripts/tem.py doctor`. **Revise antes de colar:** não publique caminhos pessoais, trechos de conversas ou chaves.

## Mandar código

1. Faça um fork e crie um branch.
2. Rode os testes (nenhum deles toca no seu `~/.claude`):

   ```bash
   python -m unittest discover -s tests
   claude plugin test src/mod
   ```

3. Abra um pull request explicando o que mudou e por quê.

## Princípios do projeto

- Só recomendar: nunca executar `/clear`, `/compact`, `/model` ou mudar configuração sem o usuário.
- Tudo local, sem chamadas de rede.
- Nenhuma porcentagem de economia sem medição.
- Nunca cortar raciocínio, testes ou segurança para poupar tokens.
