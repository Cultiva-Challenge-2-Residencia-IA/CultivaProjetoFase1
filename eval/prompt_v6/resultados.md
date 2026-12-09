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

### v6 B (fixada antes de medir)

Muda só a regra 10, para abster só quando nenhum trecho trata do assunto da pergunta. Se algum trecho trata do assunto, mesmo sem responder tudo, vale a regra 8: responder com o que ele diz. O resto do prompt fica igual ao da A.
