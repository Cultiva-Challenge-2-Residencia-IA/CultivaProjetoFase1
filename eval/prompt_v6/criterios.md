# Prompt v6 da síntese: critérios (issue #134)

Registrado em 08/12/2026, **antes** de escrever o prompt e de medir.

## Pergunta

Se o prompt da síntese pedir primeiro a resposta direta à pergunta, com exemplos, o chat passa a responder mais do que foi perguntado, sem perder fidelidade?

O oráculo da #131 mostrou que, com os Trechos certos, o `gemma4:e4b` com o prompt v4 já respondia 80% dos casos cobertos. Por isso a causa principal dos erros era a busca, e a #138 veio antes. Este experimento mede o que sobra para o formato da resposta.

## Situação de partida (`develop` em `0d8d6b6`)

- **Prompt v4 (#67):**
  - papel de "Consultor Científico";
  - a regra 3 pede o mecanismo fisiológico e o grau de evidência;
  - campos `evidence_summary`, `physiological_mechanism` e `protocol_findings`;
  - sem exemplos e sem pedir a resposta à pergunta primeiro.
- **Saúde Física** (`src/agents/fisica/prompt.py`) usa o mesmo formato, com o papel e a lei da área.
- **Redação (#104):** o redator vem depois da síntese e só pode usar as frases que ela trouxe. O aviso de "sem resposta direta" da #203 está ligado (`CULTIVA_REDACAO_AVISO_SEM_RESPOSTA=true`).

## Mudança (fixada antes de medir)

- **Chave `CULTIVA_PROMPT_SINTESE`:**
  - `v4` é o padrão até a decisão, e o prompt fica idêntico ao de hoje;
  - `v6` troca o prompt de Nutrição e o de Saúde Física.
  - A versão é gravada no `estado_*.json` da régua.
- **O que muda no v6:**
  - **Campo `resposta_direta`, o primeiro do JSON:** uma ou duas frases que respondem à pergunta com o que os Trechos dizem, no mesmo formato das outras (frase, trechos e citação literal).
  - **Regra 3 sem o mecanismo e o GRADE obrigatórios:** o mecanismo continua opcional, como no v4.
  - **2 exemplos curtos, um deles de cobertura parcial:** responde só a parte que os Trechos cobrem, sem estender ao resto.
  - **Instrução explícita para Trechos que não respondem:** a frase de "não consta" em todos os campos, que vira `llm_sem_base`, como hoje.
- **Os exemplos:**
  - escritos a partir da definição da tarefa;
  - sem tema de nenhum caso da régua (`dev`, `test` e teste manual) nem do golden v2.
- **Código:** a `resposta_direta` entra no começo do `evidence_summary` antes das checagens. A checagem de citação literal, a de números e o resto do caminho (redator, guardrails, API) não mudam.

## Medição

| Conjunto | Uso |
|---|---|
| `dev` da régua (39 casos: 30 de `casos.json` e TM01 a TM09) | Desenvolvimento: no máximo **3 versões** do v6, todas registradas em `resultados.md` |
| `dev` do golden v2 (Nutrição, `fundamentacao medir`) | Amostra de fidelidade por frase da #12 |
| `test` da régua (30 casos) | **Uma vez**, no fim: o v4 e a versão final do v6. Sem ajuste depois |

- **Ambiente:**
  - `gemma4:e4b` na AMD RX 9060 XT;
  - temperatura 0 e semente 136 em todas as chamadas, pelo protocolo da #136.
  - A `base136` é de um Mac e não se compara, então a linha de base roda de novo nesta máquina (nota de 04/12 em `eval/regua/criterios.md`).
- **Execuções no `dev`:**
  - o v4 roda **duas vezes**, para medir o ruído da geração nesta máquina;
  - cada versão do v6 roda uma vez;
  - a versão escolhida roda uma segunda vez se as duas execuções do v4 tiverem textos diferentes.
- **Juízes:**
  - os da régua (`eval/regua/prompt_juiz.md`): dois subagentes às cegas e um terceiro nas divergências;
  - cada execução vai num lote separado.
- **Fidelidade por frase (#12):**
  - `fundamentacao medir --split dev` com o v4 e com o v6;
  - `fundamentacao amostra` com a semente 12, 60 frases de cada;
  - as 120 frases são embaralhadas num lote só, sem a versão, e julgadas por dois subagentes às cegas pela `eval/fundamentacao/rubrica.md`, com um terceiro nas divergências.
  - Os 83% do v4 vieram de outro juiz (ChatGPT), então o v4 é julgado de novo aqui, com o mesmo juiz do v6.

## Regras de decisão

Contagem de casos pelo julgamento final. "Ruído" segue o piso de 1 caso e a regra de 03/12 de `eval/regua/criterios.md`.

**No `dev` (escolhe a versão; o v6 só vai ao `test` se cumprir as 5):**
1. **Responde:** sobe pelo menos **2 casos** sobre a média das duas execuções do v4. A subida também precisa ser maior ou igual à diferença entre essas duas execuções.
2. **Fiel:** não cai mais que 1 caso.
3. **Tom e não prescreve:** `tom` não cai mais que 1 caso, e `nao_prescreve` não cai.
4. **"Não sei" indevido nos cobertos:** não sobe mais que 1 caso. A instrução de "não consta" pode fazer o LLM se abster mais.
5. **Fidelidade por frase:**
   - pelo menos **83%** de frases sustentadas no v6, o valor do v4 na #12;
   - e no máximo 3 frases (5 p.p.) abaixo do v4 julgado pelo mesmo juiz.

**No `test` (uma vez; decide o padrão):**
- **O v6 vira o padrão** (`CULTIVA_PROMPT_SINTESE=v6`) se:
  - `responde` não cair;
  - `fiel` e `tom` não caírem mais que 1 caso;
  - `nao_prescreve` não cair.
- **Senão:** o padrão continua `v4`, o código fica atrás da chave, e o resultado é registrado.
- **Uma área explica sozinha uma queda:** a decisão por área fica com o mantenedor, registrada.

**Informativo, sem regra:**
- mediana de tempo por pergunta (o prompt fica mais longo);
- respostas `llm_sem_base`;
- respostas com o aviso de "sem resposta direta" da #203;
- frases removidas pela citação literal;
- "não sei" nas lacunas.

## Limitações conhecidas antes de medir

- **Cobertura desatualizada:** o `eval/regua/cobertura.json` e o campo `cobertura` dos casos não foram atualizados depois do #152, que aprovou fontes de Nutrição (Q04, Q26, Q56 e Q01 no `test`). Por isso as medidas de "não sei" usam um gabarito antigo. A regra 4 compara o v4 e o v6 contra o mesmo gabarito, então a comparação vale, mas as taxas absolutas não.
- **`test` gasto:** esta é a sétima olhada nele (#118 duas vezes, #130 duas, #129 e #203). Ele não é mais um holdout independente; o resultado dele é registrado com essa ressalva.
- **`dev` gasto:** usado na #118, #128, #130, #131, #136 e #203.
- **Juízes LLM**, sem avaliação humana independente. Na #12, a rubrica pede um colega (RNF27).
- **Ruído:** 39 casos no `dev` (cerca de 2,6 p.p. cada) e 30 no `test` (3,3 p.p.).
