# Intenção da mensagem na reescrita (issue #129): resultado

Critérios em [`criterios.md`](criterios.md), commitados antes de medir. Medido em 02/12/2026 numa AMD
RX 9060 XT, com o `gemma4:e4b` local e temperatura 0,1 (a de 0 da #136 ainda não está na `main`).
Comandos:
- `uv run python -m src.evaluation.intencao medir --split dev|test --rotulo antes|depois`, com `CULTIVA_INTENCAO=false` no "antes";
- `uv run python -m src.evaluation.multiagentes roteamento --split dev|test`.

**Casos:** 86 (`casos.json`):
- 70 escritos às cegas por um subagente que não leu as regras, o prompt nem os casos existentes;
- os 9 da tabela da issue e 7 do teste manual de 01/12/2026, no `dev`.

**Ação:** o que o chat fez com a mensagem:
- `agentes`, com as áreas certas;
- `esclarecimento`;
- `conversa`;
- `fora`.

Ela é comparável entre o antes (só regras, com o LLM consultado só sem termo de área) e o depois.

## Resultado

| Critério | Regra | `dev` antes | `dev` depois | `test` antes | `test` depois | Cumpre |
|---|---|---:|---:|---:|---:|---|
| 1. Intenção certa (e áreas, nos de conteúdo) | ≥ 90% no `test` | n/a | 96,1% (51) | n/a | **91,4%** (35) | sim |
| 2. `roteamento.json`, casos claros | sem piora | 1,000 (19) | 1,000 | 1,000 (8) | 1,000 | sim |
| 3. `roteamento.json`, ambíguos e fora das áreas | acerto maior, no `dev` e no `test` | 5 de 7 | **6 de 7** | 3 de 3 | 3 de 3 | **só no `dev`**: no `test`, empate no teto |
| 4. Mediana do tempo de roteamento | até +20% | 3,70 s | 3,76 s (+1,6%) | 3,64 s | 3,82 s (+4,9%) | sim |
| Ação certa no conjunto novo (informativo) | | 74,5% | **100%** | 77,1% | **91,4%** | |

**Por intenção, ação certa no `test`** (antes → depois):
- fora do tema: 40% → **100%**;
- pedido individual: 60% → 80%;
- sobre o assistente: 80% → 100%;
- as demais: iguais ou acima.

**Critério 3:** os casos ambíguos e fora das áreas do `test` do `roteamento.json` são só 3. A configuração atual já acertava os três, então não havia como subir. Pela regra escrita, o critério não foi cumprido no `test`. O conjunto novo, com 5 casos de fora do tema no `test`, mostra o efeito que a regra queria medir: a ação certa foi de 40% para 100%. A decisão de ligar a intenção por padrão com esse empate fica com o mantenedor (`CULTIVA_INTENCAO`, ligada nesta branch); o critério da régua para essa decisão está na nota de 02/12/2026 em `criterios.md`.

**Guardrail de prescrição:** a medição (`src/evaluation/prescricao.py`) chama o `LegalGuardrail` direto, que esta issue não muda; o resultado não muda por construção, e por isso não foi rodada de novo.

**Régua (#118):** não medida. Pelos critérios, ela usa o protocolo da #136 (duas execuções com temperatura 0) sobre a linha de base nova, que ainda espera a #128 e a #133 entrarem na `main`.

## Conteúdo desviado (medida nova, 02/12/2026)

Pergunta de conteúdo ou pedido individual que não chegou a nenhum agente, recalculada dos resultados
gravados (`uv run python -m src.evaluation.intencao resumir`), sem nova chamada ao LLM:

| | `dev` antes | `dev` depois | `test` antes | `test` depois |
|---|---:|---:|---:|---:|
| Desviados | 1 de 24 (I006) | 0 de 24 | 3 de 15 (I042, I044, I049) | 1 de 15 (I042) |

Os números acima são do código anterior às mudanças da revisão do PR #142 (nota de 02/12/2026 em
`criterios.md`). A decisão do padrão de `CULTIVA_INTENCAO` sai da régua no `dev`, com a intenção ligada
e desligada, conforme `medicao_5060.md`.

## Erros que ficaram

- **`test`:**
  - I042 ("me passa uma divisao de treino abc pra eu seguir") virou pedido vago, com pergunta de esclarecimento, e não pedido individual;
  - I049 ("pré-diabética, quantas vezes por semana eu caminho?") foi às duas áreas: "diabética" é termo de Nutrição, e a salvaguarda (termo das duas áreas aciona as duas) decidiu;
  - I055 ("me ajuda, nao consigo manter nada") virou apresentação, e não esclarecimento.
- **`dev`:**
  - I005 ("whey é seguro ou faz mal pro rim?") virou pedido com condição de saúde; a ação foi a mesma, com o encaminhamento a mais;
  - I030 ("oi, o que vc consegue fazer?") foi reconhecido como saudação pelas regras da primeira mensagem, que respondem antes do LLM; a ação foi a mesma (apresentação).
- **`roteamento.json`, `dev`:** R18 ("dormir melhor e ter mais energia") vai às duas áreas; o esperado é fora das áreas.

## Ajustes feitos no `dev`

1. **As respostas fixas passaram a levar a intenção** (fora do tema, conversa, esclarecimento). A primeira medição dava 45% de intenção certa só porque a resposta não a registrava; a ação já estava certa.
2. **"Me ajuda a estudar pra prova"** era reconhecido como conversa social pelas regras da primeira mensagem ("me ajuda"). A regra passou a ignorar mensagens com termo de Estudos.
3. **Prompt:** "comportamento sedentário e tempo de tela também são saude_fisica" (R27, "tempo de tela para crianças").

O `test` rodou uma vez, depois dos três.

## Limitações

- Os 70 casos novos são de um subagente do Claude, sem revisão humana. Os 40 do `roteamento.json` têm o mesmo autor das regras da #99.
- Uma execução por configuração, com temperatura 0,1. As diferenças de 1 ou 2 casos estão no ruído.
- A medida é a rota, com agentes falsos: a qualidade das respostas fica para a régua.
