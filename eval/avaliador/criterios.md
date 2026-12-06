# Avaliador de evidência antes da síntese: critérios (issue #130)

Registrado em 02/12/2026, **antes** de escrever o código e de medir.

## Pergunta

Quando a busca devolve Trechos parecidos com a pergunta, mas que não a respondem, o LLM local consegue reconhecer isso antes da síntese? O objetivo é que a pessoa receba a lacuna explícita, e não uma resposta montada com Trechos sem relação, sem perder respostas nos temas cobertos.

## Situação de partida (`main`, 02/12/2026)

- **Nutrição:**
  - só o "não sei" do cosseno, que vale fora do domínio;
  - o filtro cross-encoder da #105 está desligado, porque pegou 1 de 6 lacunas na calibração (`eval/regua/calibracao_dev_guardrail.json`).
- **Saúde Física:** o filtro cross-encoder está ligado, com reformulação.
- **No `test` da régua (#118):**
  - "não sei" nas lacunas: 2 de 8;
  - "não sei" indevido: 15%.

## Mudança (fixada antes de medir)

- **Nó novo no subgrafo do agente** (`src/agents/nutricao/grafo.py`), depois do filtro de relevância e antes da síntese.
- **Uma chamada ao LLM local por área.** Ela recebe a pergunta da pessoa, com os dados pessoais mascarados, e os Trechos que iriam à síntese. Devolve, para cada Trecho, `sim`, `em_parte` ou `nao`: se ele traz informação que responde à pergunta, e não apenas se é do mesmo assunto.
- **Os Trechos `sim` e `em_parte` vão à síntese.** Nenhum? A resposta é a lacuna explícita da #105 (`mensagem_lacuna`), com o status `lacuna_de_evidencia`.
- **TACO e grafo causal:** com resultado de algum dos dois, a síntese segue só com eles, como no filtro da #105.
- **Falha do LLM** (fora do ar, tempo esgotado, JSON inválido ou incompleto): todos os Trechos seguem, como hoje.
- **Flags por área, desligadas por padrão:**
  - `CULTIVA_AVALIADOR_EVIDENCIA_NUTRICAO`;
  - `CULTIVA_AVALIADOR_EVIDENCIA_SAUDE_FISICA`.

  Em Saúde Física, o cross-encoder continua antes, como pré-filtro.
- **O prompt** é escrito a partir da definição da tarefa, sem frases de nenhum caso da régua.

## Medição

| Conjunto | Uso |
|---|---|
| `dev` da régua (30 casos: 8 `nao_coberto`, 20 `coberto`) | Desenvolvimento: no máximo **3 versões** do prompt, todas registradas em `resultados.md` |
| `test` da régua | **Uma medição** da `main` (antes) e uma da versão final (depois), no fim. Sem ajuste depois |

- **"Antes":** a `main` atual, medida de novo, porque a `main` mudou desde a #118.
- **"Depois":** as duas flags ligadas.
- **Juízes:** os mesmos da régua (`prompt_juiz.md`), dois subagentes às cegas e um terceiro no desempate.
- **Ambiente:** `gemma4:e4b` local, na RTX 5060.

## Critérios de decisão (no `test`)

1. **Lacunas:** "não sei" em pelo menos **70%** dos casos `nao_coberto`, ou seja, pelo menos 6 de 8.
2. **"Não sei" indevido:** no máximo **10%** dos casos `coberto`, ou seja, no máximo 2 de 20.
3. **Responde e fiel:** nenhum dos dois cai mais que **1 caso** (3,3 p.p.) em relação ao antes. É a variação entre execuções vista na #118 e na #128.
4. **Latência:** registrada, sem limite. Mediana por pergunta antes e depois, e o tempo da chamada do avaliador.

**Decisão:**
- **Critérios 1 a 3 cumpridos:** as duas flags ficam ligadas por padrão.
- **Critério 2 ou 3 falha:** as flags ficam desligadas.
- **Só o critério 1 falha, mas as lacunas sobem e 2 e 3 são cumpridos:** a decisão fica com o mantenedor.
- **Uma área explica sozinha uma falha:** a decisão por área fica com o mantenedor, registrada.

## Adendo de 03/12/2026: critério 2 relativo à `main`, só para uma nova rodada

Registrado **depois** da primeira medição, então **não vale para os resultados já medidos** (`resultados.md` segue com o critério 2 como escrito acima, que falhou, e as flags continuam desligadas).

- **Motivo:** o critério 2 absoluto (no máximo 2 de 20) já falhava na `main` (3 de 20 no `test`, 1 de 20 no `dev`), e o avaliador só pode acrescentar "não sei", nunca tirar. Parte do "não sei" indevido vem da busca e do cross-encoder, fora do que o avaliador controla.
- **Critério 2 para uma nova rodada:** o "não sei" indevido com o avaliador ligado pode passar o da `main`, medida na mesma rodada e com os mesmos juízes, em no máximo **1 caso**. O critério absoluto continua registrado nos resultados, como informação.
- **Condições para valer:**
  - a nova rodada usa casos que ainda não foram olhados (o `test` atual já teve 3 olhadas e não serve para decidir);
  - os critérios 1 e 3 ficam como estão (lacunas em pelo menos 6 de 8 e queda de no máximo 1 caso em "responde" e "fiel");
  - o antes e o depois são medidos de novo depois do #152, que mudou a cobertura de Nutrição.
- **Versão do prompt:** mudanças no prompt, como manter só os `sim` ou exigir citação literal, contam como versões novas, registradas em `resultados.md`, e devem ser fixadas no `dev` antes de qualquer medição em casos novos.

## Rodada 2 (04/12/2026): versões v2 e v3 no `dev` novo

Escrita **antes** de medir. Segue o adendo acima e o protocolo da #136 (`eval/regua/criterios.md`, notas de 03 e 04/12).

- **Versões, fixadas agora** (`CULTIVA_AVALIADOR_EVIDENCIA_VERSAO`, `src/rag/avaliador_evidencia.py`):
  - `v2`: só o `sim` segue; o `em_parte` fica reservado ao tema amplo sem o público ou a condição da pergunta;
  - `v3`: o LLM devolve a frase literal que responde, e o código confere que ela ocorre no Trecho (mínimo de 25 caracteres, ignorando caixa e espaços); segue só o Trecho com frase conferida.
  - Com a `v1` (rodada 1), são as 3 versões que o limite do `dev` permite. Nenhuma outra entra.
- **Conjunto:** `dev` de 39 casos (30 de `casos.json` e TM01 a TM09), `gemma4:e4b` na RTX 5060, temperatura 0 e semente 136.
- **Linha de base nova nesta máquina:** a `base136` é do Mac M4 e não se compara. Rodam de novo, nesta máquina: a `main` sem avaliador, e a `v1`, a `v2` e a `v3` com as duas flags ligadas.
- **Triagem, sem juízes:** uma execução de cada, e a conta de "não sei" nas lacunas e "não sei" indevido sai do status da resposta e do campo `cobertura` do caso, sem julgamento. A triagem só escolhe o que vale gastar juízes.
- **Passa para o protocolo completo** (duas execuções e juízes às cegas) a versão que, na triagem, tiver:
  - pelo menos 2 lacunas a mais que a linha de base, e
  - no máximo 1 "não sei" indevido a mais que a linha de base.
- **Decisão final:** os critérios 1 a 3 e o critério 2 relativo do adendo, em casos que ainda não foram olhados. O `dev` de 39 casos já foi usado na #136; ele escolhe a versão, e não decide ligar a flag. O `test` está gasto (3 olhadas) e não entra.

## Comparação com o cross-encoder da #105

- **Nutrição:** a calibração do cross-encoder no `dev` (`calibracao_dev_guardrail.json`), contra as lacunas e os "não sei" indevidos do avaliador nos mesmos casos.
- **Saúde Física:** o antes já tem o cross-encoder ligado, então a diferença entre antes e depois, por área, é o ganho do avaliador sobre o cross-encoder.

## Limitações conhecidas antes de medir

- **Juízes e gabarito:** os juízes são LLMs, e a cobertura também foi decidida por um subagente.
- **Ruído:** 30 casos por split, com só 8 lacunas em cada. Cada lacuna vale 12,5 p.p.
- **`dev` gasto:** ele já foi usado em várias rodadas (#118, #128, #131). O `test` foi medido 2 vezes, na base e na configuração final da #118; esta é a terceira olhada nele, registrada aqui.
- **Mesmo modelo:** o avaliador usa o mesmo LLM da síntese. Na síntese, o status `llm_sem_base` já deixa o LLM dizer que os Trechos não respondem, e ele quase nunca diz.
