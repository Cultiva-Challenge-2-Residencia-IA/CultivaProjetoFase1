# Checagem por regras de que a frase decorre da citação (issue #135): resultado

Registrado em 08/12/2026. Critérios definidos antes de medir em
[`entailment_criterios.md`](entailment_criterios.md), num commit anterior ao código. Código em
`src/evaluation/entailment_regras.py`; fora do produto.

## Conclusão

**As regras não passaram na triagem e nada foi ligado.** A versão final (v2) achou 5 de 14 parciais
no `dev` (36%), com 4 de 73 sustentadas removidas (5,5%). A triagem pedia ≥ 50%. É o mesmo nível do
`gemma4:e4b` da #86 (36% no `dev`) e mais que o NLI (14%).

**Amostra nova (08/12/2026, [`resultado_amostra_135_gemma4.md`](resultado_amostra_135_gemma4.md)):**
gerada com a `develop` atual, sem esperar o prompt v6 (adendo dos critérios, troca de gatilho ainda não
aprovada pelo mantenedor). 8 das 60 frases são parciais (13,3%), acima do limite de 10%: o exagero
continua relevante. Como as regras não passaram na triagem, o que resta é um verificador maior: um
modelo local maior num hardware que o comporte, ou o Groq, se um adendo ao ADR 0003 permitir.

## Por que as regras não bastam

As regras pegam o exagero que deixa marca nas palavras:

- obrigação que o Trecho não tem: "deve" no lugar de "amplia o aporte" (F030) ou de "permite" (F017);
- qualificador perdido: "barreiras adicionais" virando "barreiras" (F006, F024);
- dose perdida: os 75 mg da vitamina C (v5-F042).

As outras 9 parciais do `dev` perdem um contexto que não aparece na sentença:

- o público estudado: só mulheres, que vira "indivíduos" (v5-F003);
- o grupo do estudo: a orientação foi do grupo controle (F045, v5-F053);
- a condição: a tabela é de pós-bariátrica (F042) e o recorte, do tratamento da obesidade (v5-F012);
- a modalidade: o atraso da fadiga é para exercício intermitente (F036);
- o alcance: os extratos de Camellia viram "a planta" (F020).

A F023 ("alguns estudos") e a F025 (a exceção do artigo) têm a ressalva fora da sentença mais
parecida com a frase. Uma terceira versão só daria para fazer com palavras escolhidas caso a caso, o
que é ajuste à amostra, e não foi feita.

## Versões (`dev`)

| Versão | O que muda | Parciais achadas | Sustentadas removidas | Taxa projetada (antes: 83,9%) |
|---|---|---:|---:|---:|
| v1 | Força, atribuição, ressalva genérica ("pode", "alguns", "em geral"...) e número acrescentado | 2/14 (14%) | 7/73 (9,6%) | 84,6% |
| **v2 (final)** | Ressalva só com qualificadores de alcance ("adicionais", "outros", "alguns estudos", "após", "no tratamento"...) e dose perdida (mg, g, kcal, ml) | **5/14 (36%)** | **4/73 (5,5%)** | 88,5% |

Por regra, na v2 (parciais / sustentadas marcadas): força 2 / 1; ressalva 2 / 2; dose 1 / 2;
atribuição 0 / 0; número 0 / 0. Na v1, a ressalva genérica marcou 7 sustentadas e nenhuma parcial: o
"pode" está em quase toda sentença dos Trechos.

## `test` (v2, uma vez, só indicação)

| Parciais achadas | Sustentadas removidas | Taxa projetada (antes: 84,8%) |
|---:|---:|---:|
| 3/5 (60%) | 3/28 (10,7%) | 92,6% |

**Não vale como resultado.** Os 3 acertos são a mesma afirmação sobre creatina atribuída à SBME,
repetida nas amostras v4 e v5 (v4-F057, v5-F047, v5-F030), e todos vieram da regra de atribuição, que
foi escrita por quem já conhecia esse caso (a contaminação está registrada nos critérios). Além disso, a
fonte é de fato da SBME, mas o nome da fonte gravado no Trecho não diz isso. Se a carga passasse a
instituição da fonte, a regra deixaria de marcar as três. As remoções indevidas são a frase da B12
("é necessária", duas vezes) e uma enumeração do estudo de ultraprocessados.

## Tempo

Cerca de 0,1 ms por frase, sem modelo. Se um dia passar, o custo no produto é desprezível.

## Arquivos

[`exagero_regras-v1_dev.json`](exagero_regras-v1_dev.json),
[`exagero_regras-v2_dev.json`](exagero_regras-v2_dev.json),
[`exagero_regras-v2_test.json`](exagero_regras-v2_test.json).
