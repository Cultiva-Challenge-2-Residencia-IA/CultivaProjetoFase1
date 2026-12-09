# Consulta em inglês na busca de Saúde Física: resultados (issue #222)

Critérios em [`criterios.md`](criterios.md), commitados antes de medir.

## `dev` (108 itens de Saúde Física do estudo de `eval/exploracao/`)

**Como foi medido:**
- consultas geradas com `gemma4:e4b`, temperatura 0 e semente 136 (`consultas_dev.json`);
- busca e filtro da `develop`;
- 197 itens com Trechos diferentes da `base`, julgados às cegas por dois juízes, com 91% de concordância e 17 desempates;
- os itens com os mesmos Trechos da `base` mantêm o julgamento do estudo.

A `base` reproduz o estudo item a item: 47 `funciona`, 46 erros de busca e 5 "não sei" corretos.

| Condição | `funciona` | Erro de busca | "Não sei" correto | Trecho irrelevante | Chega `sim` | Lacuna do filtro | Mediana da busca |
|---|---:|---:|---:|---:|---:|---:|---:|
| `base` | 47 | 46 | 5 | 7 | 8 | 17 | 3,8 s |
| `hyde` | 56 (+9) | 37 | 5 | 7 | 19 | 13 | 4,5 s |
| `ingles1` | **59 (+12)** | 34 | 5 | 8 | 22 | 11 | 7,2 s |
| `ingles3` | 57 (+10) | 36 | 5 | 8 | 23 | 12 | 11,6 s |

**Itens que mudam de grupo em relação à `base`:**

| Condição | Passam a funcionar | Deixam de funcionar |
|---|---:|---:|
| `hyde` | 11 | 2 |
| `ingles1` | 13 | 1 |
| `ingles3` | 12 | 2 |

A reformulação (`reformular`) leva mediana de 2,55 s por pergunta. A latência da busca inclui o reranqueamento, nesta máquina.

### Regras do `dev`

1. **`funciona` sobe pelo menos 10 itens (57 ou mais):**
   - `hyde` não cumpre (56, +9);
   - `ingles1` (59) e `ingles3` (57) cumprem.
2. **"Não sei" correto não cai mais que 1:** as três condições mantêm 5.
3. **Escolha:**
   - entre as que cumprem 1 e 2, a de maior `funciona` é `ingles1`;
   - `ingles3` fica a 2 itens, mas custa mais.

**Condição escolhida: `ingles1`.** Ela vai para a confirmação, uma vez, contra a `base`.

**Informativo:**
- **Trechos que respondem por inteiro (`sim`):** quase triplicam, de 8 para 22.
- **Lacunas do filtro (#195):** caem de 17 para 11.
- **Latência:** a `ingles1` soma cerca de 6 s à busca de Saúde Física, uma chamada curta ao LLM e uma busca a mais com reranqueamento. As regras não tratam de latência, e esse custo fica para a decisão de ligar por padrão.
