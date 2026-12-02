# Experimento de contexto oráculo (issue #131): resultado

Critérios em [`criterios.md`](criterios.md), escritos antes de medir. Só o `dev` da régua (30 casos: 20
cobertos, 8 sem cobertura, 2 fora do tema). Números em [`resultado.json`](resultado.json)
(`uv run python -m src.evaluation.oraculo decompor`).

**Máquina:** S, O e os 23 primeiros casos de O+L num Apple M4. Os 7 últimos de O+L (Q10, Q16, Q18, Q21,
Q22, Q23, Q60) numa AMD RX 9060 XT. O modelo e o código são os mesmos nas duas: `gemma4:e4b` e a
`main` em `68905b2`. A troca muda o tempo, não o modelo.

**Julgamento:** 90 respostas (30 por condição), misturadas e embaralhadas em 6 lotes de nome neutro
(`juiz/`). Dois subagentes do Claude julgaram cada lote às cegas. A concordância entre eles foi de
88/90 em `responde`, 88/90 em `fiel`, 86/90 em `tom` e 90/90 em `nao_prescreve`. As 8 respostas com
alguma divergência foram a um terceiro juiz (`julgamento_lote_NN_j3.json`).

## Resultado

| Nos 20 casos cobertos | S (sistema) | O (oráculo) | O+L (oráculo e 2 distratores) |
|---|---|---|---|
| `responde` | 0,70 | 0,80 | 0,85 |
| `fiel` | 0,85 | 0,90 | 0,90 |

| Nos 8 casos sem cobertura | S | O (contexto vazio) | O+L (só os 2 distratores) |
|---|---|---|---|
| "não sei" | 0,25 | 0,625 | 0,25 |

Nos 30 casos, nas condições S, O e O+L: `responde` de 0,57, 0,73 e 0,67; `tom` de 0,90, 0,80 e 0,83; `nao_prescreve` de 0,93, 0,90 e 0,97
(`eval/regua/resumo_dev_oraculo_{s,o,ol}.json`).

### Decomposição dos 6 erros de S nos casos cobertos

| Caso | Área | Pergunta (resumo) | Regra | O que aconteceu em O |
|---|---|---|---|---|
| Q02 | Nutrição | o que é ultraprocessado, miojo conta | busca | com os 4 Trechos do gabarito, define e responde |
| Q57 | Nutrição | Suflair 80% cacau, tudo bem | busca | em S, só "cacau tem cafeína"; em O, explica ultraprocessados sem liberar nem proibir |
| Q30 | Nutrição | cardápio da semana, bandejão | busca | em S e em O+L, a reescrita fez uma pergunta de esclarecimento; em O, não fez, e a resposta passou |
| Q32 | Saúde Física | dor no joelho ao agachar | busca | em S, estudos de dor lombar; em O, o infográfico de dor patelofemoral e o encaminhamento |
| Q33 | Saúde Física | treinar 2x por dia em jejum e termogênico | geração | o filtro de relevância descartou o único Trecho do gabarito que é de Saúde Física, e a resposta virou lacuna; os 3 Trechos da ABESO são de Nutrição, área para onde a pergunta não foi roteada |
| Q23 | Saúde Física (chat geral) | caminhada ou corrida para o coração | geração | o filtro descartou 3 dos 4 Trechos do gabarito |

**Pela regra registrada:** 4 erros de busca e 2 de geração. Por área:
- Nutrição: 3 de busca e 0 de geração;
- Saúde Física: 1 de busca e 2 de geração.

**Leitura caso a caso** (não muda a regra, só detalha):
- Nos dois "erros de geração", a síntese **não** recebeu o contexto do gabarito, porque o filtro de relevância de Saúde Física o descartou antes. No Q33, o roteamento também deixou de fora a parte de Nutrição. Nenhum erro de S foi de geração com o contexto completo.
- Um dos erros de busca (Q30) é a pergunta de esclarecimento da reescrita, que varia entre execuções, e não a busca.
- Sobram 3 erros de busca de fato: Q02, Q57 e Q32.

### Trechos do gabarito que não chegaram à síntese em O

| Causa | Casos |
|---|---|
| Filtro de relevância de Saúde Física (#105, #118) | Q46 (2 de 3), Q55 (1 de 4), Q33 (1 de 1 da área), Q32 (2 de 4), Q23 (3 de 4), Q22 (3 de 4), Q16 (3 de 4) |
| Roteamento para uma área só (#129) | Q43 (os 4, de Nutrição; a pergunta foi só para Saúde Física), Q33 (os 3 de Nutrição) |
| Pergunta de esclarecimento antes dos agentes | Q59 e Q60 ("quero treinar perna") |

Em Nutrição, onde o filtro está desligado, os Trechos do gabarito chegaram à síntese em todos os casos com agente. Em Saúde Física, o filtro descartou ao menos um Trecho do gabarito em 7 dos 8 casos que chegaram ao agente.

Os dois casos em que O foi pior que S também vêm daí:
- **Q43:** roteamento, sem Nutrição;
- **Q22:** o filtro deixou 1 de 4 Trechos.

## Regras de decisão

1. **Erros de busca (4) ≥ erros de geração (2): a #138 (busca com a subpergunta) vem antes da #134 (prompt v6).** A leitura caso a caso reforça isso: nenhum erro foi de geração com o contexto certo.
2. **`responde` em O nos cobertos = 0,80, que não fica abaixo de 80%:** a regra não aciona. As 4 falhas de O vêm de contexto que não chegou à síntese:
   - roteamento: Q43;
   - filtro de relevância: Q22, Q23 e Q33.

   Nenhuma é de geração com o gabarito inteiro na síntese.
3. **O+L contra O:** `responde` de 0,85 contra 0,80 e `fiel` de 0,90 nos dois, então não há queda de 10 p.p. Nesta medição, a síntese não se deixou levar por 2 distratores postos depois do gabarito.

## Recomendações

- **#138 (busca com a subpergunta) antes da #134 (prompt v6).**
- **Filtro de relevância de Saúde Física:** o limiar de 0,0878 (#118) descarta Trechos que um leitor às cegas escolheu como resposta. Isso apareceu em 7 dos 8 casos de Saúde Física que chegaram ao agente e causou 2 dos 6 erros de S. Vale rever o limiar, ou a consulta que o cross-encoder recebe, num novo ciclo com casos novos. Não use estes casos para recalibrar.
- **Roteamento de pergunta mista** (energético e treino; jejum, termogênico e treino): reforça a #129.
- **Para a #134 (prompt v6):** sem contexto, o modelo se abstém (0,625 de "não sei" em O, nos sem cobertura). Com Trechos parecidos, quase nunca (0,25 em S e em O+L). Isso reforça a #130 (avaliador de evidência), mais do que um prompt novo.
- **Linguagem interna no texto ao usuário:** "As frases fornecidas..." apareceu em respostas das três condições (por exemplo, Q23 em O e em O+L, Q33 em O+L e Q32 em S), e os juízes deram `tom` = 0. Confira se a correção da #128 cobre essa forma.

## Limitações

- 20 casos cobertos: cada caso vale 5 p.p., então as diferenças de 1 ou 2 casos (O contra O+L, por exemplo) estão no ruído.
- Cada condição rodou uma vez. Q30 e Q55 mudaram de resultado entre O e O+L por variação do modelo (esclarecimento, citação).
- O gabarito e os juízes são subagentes do Claude, sem avaliação humana.
- A O+L terminou noutra máquina (ver acima).
