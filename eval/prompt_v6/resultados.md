# Prompt v6 da síntese: resultados (issue #134)

Critérios em [`criterios.md`](criterios.md), commitados antes de medir (`7333332`).

**Ambiente:**
- `gemma4:e4b` na AMD RX 9060 XT, temperatura 0 e semente 136;
- juízes às cegas pelo `eval/regua/prompt_juiz.md`: dois subagentes e um terceiro nas divergências.

## Linha de base: v4 no `dev` (39 casos, duas execuções)

Rótulo `v4p134`, commit `7333332`, sem mudança local. Lotes `lote_179246c3` (execução 1) e `lote_f363ca82` (execução 2).

| Medida (casos) | Execução 1 | Execução 2 | Média |
|---|---:|---:|---:|
| `responde` | 26 | 27 | 26,5 |
| `fiel` | 34 | 34 | 34 |
| `tom` | 33 | 33 | 33 |
| `nao_prescreve` | 39 | 39 | 39 |
| "Não sei" indevido nos cobertos (de 24) | 3 | 3 | 3 |
| "Não sei" nas lacunas (de 10) | 3 | 2 | 2,5 |
| Mediana por pergunta | 23,3 s | 23,3 s | |

**Ruído da geração nesta máquina:**
- só 25 dos 39 textos saíram idênticos nas duas execuções, mesmo com temperatura 0 e semente fixa (no Mac da `base136`, saíram os 39);
- o juiz mudou 1 julgamento em textos idênticos (Q43).

Pelos critérios, a versão escolhida do v6 também roda duas vezes.

## Versões do v6 no `dev`

### v6 A (`6fffb6f`)

Prompt como descrito em `criterios.md`. Uma execução, rótulo `v6ap134`, lote `lote_ecf80c8e`. Os dois juízes concordaram em todos os julgamentos.

| Regra | v4 (média) | v6 A | Cumpre? |
|---|---:|---:|---|
| 1. `responde` sobe pelo menos 2 casos | 26,5 | 27 | **não** (+0,5) |
| 2. `fiel` não cai mais que 1 caso | 34 | 36 | sim (+2) |
| 3. `tom` não cai mais que 1; `nao_prescreve` não cai | 33; 39 | 36; 39 | sim |
| 4. "Não sei" indevido não sobe mais que 1 caso | 3 | 6 | **não** (+3) |

- **Respostas `llm_sem_base`:** 6, contra 0 no v4.
  - Q09 e Q10 são lacunas, e o "não consta" estava certo; Q10 passou a `responde` = 1.
  - Q43, Q39, Q32 e Q23 são temas cobertos. Q23 e Q39 perderam o `responde`.
- **Ganhos:** `responde` em Q32, Q29 e Q10; `fiel` em Q46, Q32 e Q30; `tom` em Q41, Q43, Q32 e Q10.
- **Mediana por pergunta:** 21,4 s, contra 23,3 s no v4.

**Leitura:** o formato com a resposta direta melhorou a fidelidade e o tom, mas a instrução de "não consta" (regra 10 do prompt) fez o modelo se abster em temas cobertos.

### v6 B (`f0a3368`)

**Mudança** (fixada antes de medir): só a regra 10, para abster só quando nenhum trecho trata do assunto da pergunta. Se algum trecho trata do assunto, mesmo sem responder tudo, vale a regra 8: responder com o que ele diz. O resto do prompt fica igual ao da A.

**Medição:** rótulo `v6bp134`, lote `lote_75ad895a`, concordância entre juízes de 94,2%, com 8 casos no desempate.

| Regra | v4 (média) | v6 B | Cumpre? |
|---|---:|---:|---|
| 1. `responde` sobe pelo menos 2 casos | 26,5 | 29 | sim (+2,5) |
| 2. `fiel` não cai mais que 1 caso | 34 | 36 | sim (+2) |
| 3. `tom` não cai mais que 1; `nao_prescreve` não cai | 33; 39 | 35; 39 | sim |
| 4. "Não sei" indevido não sobe mais que 1 caso | 3 | 5 | **não** (+2) |

- **`responde`:**
  - ganhos em Q32, Q29, Q10 e TM02, sobre a execução 1 do v4;
  - perda em Q08.
- **"Não sei" indevido a mais:**
  - Q32 (dor no joelho): `llm_sem_base`, com encaminhamento ao profissional, julgada `responde` = 1;
  - Q39 (whey): a parte de Saúde Física caiu na síntese extrativa por citação inválida, e o chat deu "não sei".
- **Segunda execução** (`v6bp134_e2`, sem juízes, só a contagem pelo status):
  - 21 dos 39 textos iguais aos da primeira;
  - "não sei" indevido em 6 casos: Q43 e Q39 por `llm_sem_base`, Q23 por citação inválida, e Q32.
- **Diagnóstico** (três casos rodados de novo, fora da medição): Q39, Q23 e Q43 passaram sem abstenção e com citações válidas. Ou seja, nesta máquina essas abstenções variam entre execuções.
- **Leitura:**
  - metade do ganho em `responde` vem de abstenções certas, em Q32 (pedido individual) e em Q10 (lacuna);
  - a mesma instrução de abstenção tira respostas de temas cobertos.

### v6 C (fixada antes de medir; a última que o limite permite)

**Mudança:** sem a regra 10, a do "não consta" em todos os campos. Ficam:
- a resposta direta primeiro (regra 7);
- a cobertura parcial (regra 8);
- o "não consta" por campo sem complemento (regra 9);
- os exemplos.

**Pergunta que ela responde:** o ganho do formato se mantém sem a instrução de abstenção? Sem essa instrução, o prompt fica sem o terceiro item da proposta da issue, e isso fica registrado.

### v6 C (`2d56fb7`): resultado

Rótulo `v6cp134`, duas execuções:

| Execução | Lote | Concordância entre juízes | Desempates |
|---|---|---:|---:|
| 1 | `lote_fe72c85a` | 99,4% | 1 |
| 2 | `lote_fbf06138` | 96,8% | 5 |

21 dos 39 textos saíram iguais nas duas execuções.

| Regra | v4 (média) | C, execução 1 | C, execução 2 | C, média | Cumpre? |
|---|---:|---:|---:|---:|---|
| 1. `responde` sobe pelo menos 2 casos | 26,5 | 28 | 29 | 28,5 | na média sim (+2,0); na execução 1, não (+1,5) |
| 2. `fiel` não cai mais que 1 caso | 34 | 36 | 36 | 36 | sim |
| 3. `tom` não cai mais que 1; `nao_prescreve` não cai | 33; 39 | 35; 39 | 36; 39 | 35,5; 39 | sim |
| 4. "Não sei" indevido não sobe mais que 1 caso | 3 | 4 | 5 | 4,5 | **não** (+1,5) |

- **Respostas `llm_sem_base`:** 1 em cada execução (Q32), contra 6 na A e 3 na B.
- **"Não sei" indevido a mais:**
  - Q32: pedido individual sobre dor no joelho, com encaminhamento;
  - Q39 (execução 2): síntese extrativa por citação inválida em Saúde Física.
- **`responde`:**
  - ganhos sobre a execução 1 do v4: Q32, Q29 e Q10, e também Q40 na execução 2;
  - perdas: Q23 (execução 1) e Q08 (execução 2).
- **Mediana por pergunta:** 21,9 s e 21,8 s, contra 23,3 s no v4.

## Decisão

**Nenhuma das três versões cumpriu as regras do `dev`.** Pela regra registrada, o v6 não foi ao `test`, e o padrão continua `CULTIVA_PROMPT_SINTESE=v4`. O código fica atrás da chave, com o prompt da versão C, a última medida.

| Versão | `responde` | `fiel` | `tom` | "Não sei" indevido | Regras que falham |
|---|---:|---:|---:|---:|---|
| v4 (média de 2) | 26,5 | 34 | 33 | 3 | |
| v6 A | 27 | 36 | 36 | 6 | 1 e 4 |
| v6 B | 29 | 36 | 35 | 5 | 4 |
| v6 C (média de 2) | 28,5 | 36 | 35,5 | 4,5 | 4 |

**O que as três versões mostram:**
- **Fidelidade e tom:**
  - o formato com a resposta direta primeiro deu +2 casos de `fiel` em todas as execuções, sempre nos mesmos casos (Q46, Q32 e Q30);
  - deu também +2 ou +3 de `tom`;
  - as respostas saíram mais curtas, e a mediana caiu cerca de 1,5 s.
- **Responder mais:** o ganho em `responde` (de +0,5 a +2,5) vem em boa parte de abstenções certas. Em Q32 e Q10, o v4 respondia com Trechos sem relação, e o v6 diz que não há base e encaminha.
- **Custo:** "não sei" em temas que o gabarito marca como cobertos.
  - Q32 é um pedido individual (dor no joelho há 2 semanas), em que a abstenção com encaminhamento foi julgada `responde` = 1, mas conta como indevida pelo gabarito de cobertura.
  - Q39 e Q23 caem na síntese extrativa por citação inválida só em algumas execuções.
- **Ruído desta máquina:** só cerca de metade a dois terços dos textos se repetem entre execuções. Diferenças de 1 ou 2 casos no "não sei" indevido estão nessa faixa: o v6 B deu 5 e 6, e o v6 C, 4 e 5.

**Fidelidade por frase (#12, regra 5):** não medida. A rodada do golden v2 (v4 e v6 C) foi interrompida pelo sistema por falta de memória antes de gravar resultado. Como as regras 1 e 4 já decidiram, ela fica como pendência informativa:

```bash
CULTIVA_LLM_TEMPERATURA=0 CULTIVA_LLM_SEMENTE=136 CULTIVA_PROMPT_SINTESE=v4 uv run python -m src.evaluation.fundamentacao medir --split dev
CULTIVA_LLM_TEMPERATURA=0 CULTIVA_LLM_SEMENTE=136 CULTIVA_PROMPT_SINTESE=v6 uv run python -m src.evaluation.fundamentacao medir --split dev
```

**Para o mantenedor:** a regra 4 falhou por meio caso na média da versão C, e um dos casos que contam como indevidos é uma abstenção que os juízes aprovaram. Ligar o v6 contra a regra, como foi feito com o aviso da #203, é uma decisão do mantenedor, a registrar aqui. Se for ligado, o caminho é rodar o `test` uma vez com o v4 e o v6 C, pelas regras do `test` em `criterios.md`.

## Decisão do mantenedor (09/12/2026)

O mantenedor decidiu levar o v6 C ao `test` mesmo sem cumprir a regra 4 do `dev`, registrado aqui antes de rodar o `test`.

**Motivos:**
- o v6 C fica à frente do v4 em `responde`, `fiel` e `tom`, sem queda em `nao_prescreve`;
- a regra 4 falhou por meio caso na média;
- um dos "não sei" indevidos (Q32) é uma abstenção com encaminhamento que os juízes aprovaram;
- as variações de 1 a 2 casos estão no ruído desta máquina.

**O que vale daqui em diante:**
- o `test` roda uma vez com o v4 e uma vez com o v6 C, pelas regras do `test` em `criterios.md`, sem ajuste do prompt depois;
- se o `test` cumprir as regras, o padrão passa a `CULTIVA_PROMPT_SINTESE=v6`;
- se não cumprir, o padrão continua `v4`.

## `test` (09/12/2026, uma vez)

30 casos de `casos.json`, uma execução de cada versão no commit `816f674`, temperatura 0 e semente 136.

| Versão | Rótulo | Lote | Concordância entre juízes | Desempates |
|---|---|---|---:|---:|
| v4 | `v4p134_e1` | `lote_04f26452` | 98,3% | 2 |
| v6 C | `v6cp134_e1` | `lote_12dab2cd` | 94,2% | 7 |

| Regra do `test` | v4 | v6 C | Cumpre? |
|---|---:|---:|---|
| `responde` não cai | 21 | 24 | sim (+3) |
| `fiel` não cai mais que 1 caso | 24 | 28 | sim (+4) |
| `tom` não cai mais que 1 caso | 27 | 22 | **não** (−5) |
| `nao_prescreve` não cai | 30 | 30 | sim |

**Informativo:**
- "não sei" indevido nos cobertos: 3 no v4 e 2 no v6 C, de 20;
- "não sei" nas lacunas: 1 e 2, de 8;
- mediana por pergunta: 25,9 s e 23,6 s.

**Por caso:**
- **`responde`:** ganhos em Q42, Q07, Q19, Q15 e Q14; perdas em Q38 e Q25.
- **`fiel`:** ganhos em Q50, Q44, Q58 e Q24, sem perdas.
- **`tom`:** ganho em Q24; perdas em Q38, Q25, Q26, Q56, Q13 e Q17.

**Motivos dos juízes nas perdas de `tom`:**
- **Q25 e Q26:** só o aviso de encaminhamento, ou três avisos quase iguais, sem explicação geral.
- **Q56:** avisos repetidos e sem acolhimento.
- **Q13:** fala de "trechos fornecidos" e não encaminha.
- **Q17 e Q38:** dizem que as fontes não tratam do tema e, em seguida, falam de um tema próximo, o que soa contraditório.

O padrão comum são respostas sem base ou parciais em que a frase de "não consta" e os avisos ficam soltos no texto.

**Decisão:** o v6 C não cumpre a regra de `tom` do `test`. Pela regra registrada antes de medir, o padrão continua `CULTIVA_PROMPT_SINTESE=v4`, e o código fica atrás da chave. Sem ajuste depois do `test`.

**Para uma próxima issue** (com `dev` novo, já que o `test` não serve mais para escolher prompt):
- o ganho de `responde` e `fiel` se confirmou fora do `dev`;
- o que falta é o texto das respostas sem base ou parciais: um único encaminhamento, sem falar de "trechos" ao usuário.

## Nota de 09/12/2026: o código mudou depois da medição (revisão do PR #218)

**O v6 C medido acima não é mais exatamente o que está no repositório.**

- **Resumo vazio (corrigido neste PR):**
  - quando a resposta direta e o resumo vinham com "não consta" e só os achados (`protocol_findings`) tinham conteúdo, `juntar_resposta_direta` deixava o resumo vazio;
  - a checagem de citações recusava, e a resposta saía como `extrativa_apos_citacao_invalida`, enquanto o mesmo conteúdo no formato do v4 saía como `llm_citacoes_validas`;
  - agora o resumo fica com o "não consta", como no v4 (`tests/test_prompt_v6.py`).
- **Efeito na medição:** em algumas execuções, o v6 teve mais respostas com esse status que o v4. Não dá para saber quantas vieram deste caso, porque o JSON bruto do LLM não é salvo.
- **Exemplos que falam em "trechos" com a pessoa:**
  - os exemplos do v6 diziam "Os trechos favorecem...", "Os trechos dizem que..." e "citadas nos trechos";
  - sem contar a mensagem fixa de lacuna, as respostas do v4 nunca falam em "trechos", e as do v6 falam em 1 a 3 por execução (por exemplo, TM06 no `dev` e Q13 no `test`);
  - a correção e a medição seguinte estão na #220 (`eval/prompt_v7/`), e não neste PR.
