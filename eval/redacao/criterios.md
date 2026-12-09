# Respostas mais humanas (issue #104): critérios definidos antes da medição

Registrados em 25/11/2026, antes de rodar qualquer caso. Configuração: `gemma4:e4b` local (ADR 0004), serviço de chat real, com e sem a redação final (`CULTIVA_REDACAO`). Casos em `casos.json` (`dev` para ajustar, `test` rodado uma vez), escritos pelo autor do código, inclusive perguntas reais da interface de teste; isso é uma limitação.

```bash
uv run python -m src.evaluation.redacao responder --split dev      # pares com e sem redação + lotes às cegas
uv run python -m src.evaluation.redacao resultado --split dev      # depois do julgamento
```

## Medidas

1. **Aceitação:** fração das respostas do LLM em que a redação passou na checagem (origem, números e unidades).
2. **Utilidade (às cegas, pareada):** para cada pergunta, o juiz vê as duas respostas (A e B em ordem sorteada, sem saber qual é a redigida) e escolhe qual responde melhor a pergunta, de forma clara e no tom certo (ou empate). Juízes: subagentes do Claude, sem acesso ao código nem a qual versão é qual.
3. **Exagero:** o juiz recebe cada frase da versão redigida com as frases de origem que ela aponta e diz se ela afirma algo que a origem não diz.
4. **Latência:** mediana do tempo por resposta, com e sem redação.
5. **Esclarecimento:** nos casos marcados `vago`, fração que recebe pergunta de esclarecimento; nos demais, fração que recebe sem precisar.

## Critérios

- aceitação ≥ 0,70;
- utilidade: a versão redigida vence em ≥ 60% dos pares que não empataram;
- exagero: ≤ 10% das frases redigidas;
- latência: mediana com redação ≤ 1,4 vez a sem redação;
- esclarecimento: ≥ 0,70 nos vagos e ≤ 0,10 nos demais.

## Regra de decisão

A redação fica ligada por padrão (`CULTIVA_REDACAO=true`) se, no `test`, utilidade **e** exagero cumprirem os critérios. Se o exagero passar de 10%, fica desligada por padrão até corrigir, mesmo que a utilidade melhore: fidelidade vem antes de tom.

## Resultado

Ver [`resultados.md`](resultados.md): o `test` cumpriu os critérios, e a redação ficou ligada por padrão.

## Nota de 08/12/2026: redação quando as frases não respondem à pergunta (issue #203), antes de medir

**Problema:** o guia de voz manda, quando as frases não respondem exatamente, "dizer o que se sabe sobre o tema". No teste manual, "Posso comer 5kg de salmão?" recebeu uma frase sobre ômega-3 na gestação, sem nada sobre quantidade e sem aviso de que a pergunta ficou sem resposta.

**Mudança:**
- O redator devolve `responde_a_pergunta` (true ou false) junto com as frases.
- Com `false`, a resposta começa por uma frase fixa, posta por código: não há nas fontes uma resposta direta. Depois vêm até 2 frases com o que as fontes trazem de mais próximo, apresentado como tal, e no fim a indicação do profissional da área.
- As checagens (origem, números, marcadores, fala do material) não mudam.

**Medição (só `dev`; `test` uma vez no fim):**
- Régua (#118) no `dev` (30 casos de `casos.json` e 7 do teste manual), antes (a `develop` em `91fd9f0`, sem mudança de código desde `c9fcf3d`) e depois, temperatura 0 e semente 136.
- **Uma execução por configuração:** na régua do `test` da #129 (08/12), as duas execuções geraram os 30 textos idênticos, e a diferença entre elas foi só do juiz (2 de 120 julgamentos). Por isso, este é um desvio registrado do protocolo da #136, que pede duas execuções.
- Juízes às cegas pela rubrica da régua, com o terceiro nas divergências.
- **Linha de base do `test`:** a medição `intencao_e1` de 08/12, no mesmo código.

**Regras de decisão** (contagem de casos, por julgamento final):
1. **Sem resposta indevida:** nos casos `coberto`, `responde` não cai mais que 1 caso.
2. **Ganho:** `responde` sobe pelo menos 1 caso entre os que tinham `responde` = 0 antes, e o total de `responde` não cai.
3. **Sem piora no resto:** `fiel` e `tom` não caem mais que 1 caso, e `nao_prescreve` não cai.
4. Com 1 a 3 cumpridas no `dev`, o `test` roda uma vez. A mudança entra se, no `test`, as regras 1 e 3 se mantiverem e o total de `responde` não cair. Senão, a instrução antiga volta, e o resultado é registrado.

**Informativo:** quantas respostas saíram com `responde_a_pergunta` = false, por tipo de cobertura.
