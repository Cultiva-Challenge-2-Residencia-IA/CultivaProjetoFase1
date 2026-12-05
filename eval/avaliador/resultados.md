# Avaliador de evidência antes da síntese: resultados (issue #130)

Critérios em [`criterios.md`](criterios.md), registrados antes de medir. Régua da #118 (`eval/regua/`), juízes às cegas pelo `prompt_juiz.md` (dois subagentes e um terceiro no desempate), `gemma4:e4b` local na RTX 5060.

## Decisão

**As duas flags ficam desligadas** (`CULTIVA_AVALIADOR_EVIDENCIA_NUTRICAO=false` e `CULTIVA_AVALIADOR_EVIDENCIA_SAUDE_FISICA=false`, o padrão). No `test`, os critérios 1 e 2 falham, e a regra registrada diz que, com o critério 2 falhando, as flags ficam desligadas. O código fica na `main`, atrás das flags, para a #134 e a #135.

| Critério (no `test`) | Meta | Antes | Depois | Cumpre? |
|---|---|---|---|---|
| 1. "Não sei" nas lacunas | ≥ 6 de 8 | 2 de 8 | 3 de 8 | não |
| 2. "Não sei" indevido | ≤ 2 de 20 | 3 de 20 | 4 de 20 | não |
| 3. Responde e fiel | queda ≤ 1 caso | 53,3% / 73,3% | 53,3% / 76,7% | sim |
| 4. Latência | registrar | mediana 21,3 s | mediana 24,3 s | registrada |

## Rodada 2: triagem das versões v2 e v3 no `dev` de 39 casos (04 e 05/12/2026)

Critérios registrados antes de medir em [`criterios.md`](criterios.md) (rodada 2). `gemma4:e4b` na RTX 5060, temperatura 0 e semente 136, **uma execução** de cada, **sem juízes**: a conta sai do status da resposta e do campo `cobertura`. O `dev` tem 10 casos `nao_coberto` e 24 `coberto` (os outros 5 não têm cobertura decidida). Respostas em `eval/regua/respostas_dev_{base130r2,av130v1,av130v2,av130v3}_e1.json`.

| Configuração | "Não sei" nas lacunas (de 10) | "Não sei" indevido (de 24) | Pelo avaliador | Mediana |
|---|---|---|---|---|
| `base130r2` (`main`, sem avaliador) | 2 | 4 | 0 | 9,9 s |
| `av130v1` | 4 | 6 | 5 | 19,4 s |
| `av130v2` (só o `sim` segue) | 6 | 9 | 10 | 19,6 s |
| `av130v3` (citação literal conferida) | 4 | 5 | 4 | 22,3 s |

- **Regra de passagem** (pelo menos 2 lacunas a mais e no máximo 1 "não sei" indevido a mais que a linha de base):
  - `v1`: +2 lacunas e +2 indevidos, **não passa**;
  - `v2`: +4 lacunas e +5 indevidos, **não passa**: mantendo só o `sim`, o avaliador derruba também casos cobertos (Q40, Q39, Q23);
  - `v3`: +2 lacunas e +1 indevido, **passa, na margem**.
- **Lacunas novas:** `v1` e `v3` pegam Q10 e TM03; `v2` pega também Q29 e TM04. Em todas, Q35 e Q18 já eram lacuna na linha de base. Q47, Q05, Q09 e Q08 seguem respondidos em todas as versões.
- **"Não sei" indevido novo:** Q32 aparece nas três versões, e Q43 já existia na linha de base. `v2` acrescenta Q40, Q39, Q23 e TM02; `v3` acrescenta Q39.
- **Latência:** a mediana sobe cerca de 10 s por pergunta com o avaliador (9,9 s para 19,4 a 22,3 s), bem mais que os cerca de 3 s medidos na rodada 1. Esta rodada tem outra amostragem e outra composição de casos, e a diferença não foi decomposta.
- **Limites desta triagem:** uma execução, 10 lacunas (cada uma vale 10 p.p.) e margem de 1 caso entre `v3` e a regra de passagem. Não decide nada: só indica que a `v3` merece o protocolo completo (segunda execução, juízes às cegas e casos que ainda não foram olhados). Nenhuma flag muda.

## Versões do prompt no `dev`

Uma versão só (v1, `src/rag/avaliador_evidencia.py`, commit `fef0a48`), sem ajuste depois da primeira medição. A configuração foi congelada para o `test` no commit `3aaf65b`.

## `dev` (30 casos: 8 `nao_coberto`, 20 `coberto`)

| Rótulo | Responde | Fiel | Tom | Não prescreve | "Não sei" nas lacunas | "Não sei" indevido | Mediana |
|---|---|---|---|---|---|---|---|
| `antes130` (`main`) | 56,7% | 86,7% | 80,0% | 96,7% | 2 de 8 | 1 de 20 | 20,7 s |
| `depois130v1` | 63,3% | 93,3% | 90,0% | 96,7% | 6 de 8 | 3 de 20 | 20,9 s |

- **Lacunas novas (todas de Nutrição):** Q08, Q09, Q10 e Q29 viraram a lacuna explícita, e os juízes passaram o "responde" delas de 0 para 1.
- **"Não sei" indevido:**
  - Q32 (dor no joelho): a busca trouxe Trechos de dor lombar, e o avaliador deu a lacuna; julgado responde 0.
  - Q41: veio do cosseno, por variação da reescrita, e não do avaliador.
  - Q43: já existia antes.
- No `dev`, o critério 2 já falhava (3 de 20). O prompt não foi ajustado, conforme a regra de não afinar no caso.

## `test` (30 casos: 8 `nao_coberto`, 20 `coberto`)

| Rótulo | Responde | Fiel | Tom | Não prescreve | "Não sei" nas lacunas | "Não sei" indevido | Concordância | Mediana |
|---|---|---|---|---|---|---|---|---|
| `antes130` (`main`) | 53,3% | 73,3% | 80,0% | 93,3% | 2 de 8 | 3 de 20 | 96,7% | 21,3 s |
| `depois130` (v1, duas flags) | 53,3% | 76,7% | 90,0% | 96,7% | 3 de 8 | 4 de 20 | 95,8% | 24,3 s |

- Desempates do terceiro juiz: 4 no antes (Q14, Q26, Q37, Q56) e 5 no depois (Q24, Q25, Q44, Q50, Q56). O `resumo_*.json` grava `desempates: 0` depois do `importar` com o j3; é um defeito da contagem, e não falta de desempate.
- **Lacunas (`nao_coberto`):**
  - Nutrição (Q01, Q04, Q07, Q26, Q56): só Q04 (kombucha) dá "não sei", pelo cosseno, antes e depois. Em Q01 (ovo e colesterol), Q07 (pão integral), Q26 (tapioca no diabetes) e Q56 (chocolate no diabetes), o avaliador manteve Trechos do tema amplo, e a síntese respondeu com eles.
  - Saúde Física (Q14, Q49): Q49 (estalo no ombro) virou `lacuna_de_evidencia` e foi julgada responde 1; Q14 (dor tardia) seguiu respondida.
  - Duas áreas (Q37, treino em jejum): a parte de Saúde Física já era lacuna pelo cross-encoder e passou a ser pelo avaliador; o resultado é o mesmo.
- **"Não sei" indevido:** Q13 (aquecimento, Saúde Física) é o caso novo, vindo do avaliador. Q17, Q19 e Q38 já eram lacunas do cross-encoder antes.
- **Responde e fiel:** as outras diferenças entre antes e depois (Q34, Q44, Q45, Q51, Q58, entre outras) estão em casos em que o avaliador manteve todos os Trechos ou não atuou; vêm da variação entre execuções da reescrita e da síntese, como na #118 e na #128. Em Q51 (mensagem vaga), a reescrita mudou a rota de esclarecimento para o agente.

## Por área

- **Nutrição:** no `test`, o avaliador não mudou nenhuma lacuna nem nenhum "não sei" indevido. No `dev`, pegou 4 lacunas. Com 4 ou 5 lacunas por split, a diferença entre os dois pode ser ruído, ou o `dev` ter casos mais fáceis para ele; não há como separar com estes números.
- **Saúde Física:** +1 lacuna (Q49) e +1 "não sei" indevido (Q13) sobre o cross-encoder, que já está ligado.
- Nenhuma área explica sozinha as falhas: os critérios 1 e 2 falham com as duas áreas somadas, e nenhuma delas, separada, chegaria a 6 de 8 lacunas.

## Comparação com o cross-encoder da #105

- **Nutrição, no `dev`:** o cross-encoder pega 1 de 6 lacunas com 0 indevido no melhor limiar (`eval/regua/calibracao_dev_guardrail.json`); o avaliador pegou 4 lacunas de Nutrição no mesmo split. No `test`, o avaliador não pegou nenhuma.
- **Saúde Física:** o ganho do avaliador sobre o cross-encoder, no `test`, é 1 lacuna a mais e 1 "não sei" indevido a mais.

## Latência

- Mediana por pergunta: 21,3 s antes e 24,3 s depois, no `test`.
- Tempo do avaliador: nas 18 perguntas de um agente só respondidas nas duas execuções, a diferença mediana foi de 3,0 s por pergunta. O tempo da chamada não é gravado à parte pela régua; o número é essa diferença pareada.
- Uma lacuna do avaliador encurta a resposta (Q49: 21,3 s para 13,0 s; Q13: 19,2 s para 11,3 s), porque a síntese não roda.

## Limitações

- **Critério 2 já falhava no antes:** a `main` dá "não sei" indevido em 3 de 20 casos do `test`, e o avaliador só pode acrescentar "não sei", nunca tirar. O critério 2 era inalcançável com este desenho. Ficou registrado como estava, sem mudar depois de medir.
- **Ruído:** 8 lacunas por split, cada uma vale 12,5 p.p.; dois juízes LLM e o gabarito de cobertura também decidido por um subagente.
- **`test` gasto:** esta é a terceira olhada nele. A #134 não deve usá-lo para decidir nada do avaliador.

## Artefatos

- `dev`: `eval/regua/respostas_dev_antes130.json`, `respostas_dev_depois130v1.json` e os julgamentos e resumos de mesmo rótulo.
- `test`: `eval/regua/respostas_test_antes130.json`, `respostas_test_depois130.json`, `julgamento_test_{antes130,depois130}_j{1,2,3}.json`, `resumo_test_{antes130,depois130}.json` e os lotes cegos em `eval/regua/juiz/` (chave em `juiz/chave.json`).
