# Mascote: a Cobra Fumando

Arte gerada com IA a pedido do autor do projeto; distribuída sob a licença MIT do repositório.

Homenagem aos pracinhas da FEB e à expressão "a cobra vai fumar". Não é o brasão oficial da FEB.

## Originais (`originais/`)

| Arquivo | Figura usada | Pose no mod |
|---|---|---|
| `01-sentinela.jpg` | única | `calm` (sentinela: tudo certo) |
| `02-trabalhando.jpg` | única | `work` (trabalhando, com baforadas) |
| `03-alerta-folha.jpg` | a da direita (boca aberta, fumaça densa) | `alert` |
| `04-atividades.jpg` | esquerda / centro / direita | `read` (lupa) / `edit` (máquina de escrever) / `agent` (caixa de munição) |
| `05-atividades-2.jpg` | centro / direita, espelhadas para olhar à esquerda | `think` (lápis e bloco) / `done` (concluído) |

A figura da esquerda da folha 05 (continência) não é usada. `wait` (esperando seu OK) ainda não tem arte: o mod mostra a sentinela com um balão "?" desenhado em SVG.

## Arquivos derivados

- `detalhada-<pose>.png`: cada figura recortada, sem o fundo branco (borda sem halo), com a cor levemente igualada entre as figuras, num quadrado transparente de 400 px.
- `pequena-80.png`: figura simples da faixa mínima e do toast. É a arte anterior, mantida por enquanto porque lê melhor em 26 px que um recorte da cabeça da arte nova.
- `gerar_art.py` vetoriza tudo (vtracer) e grava os `<path>` em `src/mod/hooks/art.ts`. O app recusa SVG de mod com `<image>` ou `data:`, então a faixa só desenha vetor puro. Depois, `node preview/gerar_cobra.mjs` atualiza a prévia.
