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

## Confirmação (100 perguntas novas, rodada uma vez)

**Como foi medido:**
- mesmas consultas, busca e filtro do `dev`, só com a `base` e a `ingles1`;
- 124 itens julgados às cegas por dois juízes, com 90% de concordância e 13 desempates.

A cobertura do conjunto pesa para temas que o corpus não trata: 16 cobertas, 29 parciais e 55 sem cobertura (ver a nota em `criterios.md`).

| Condição | `funciona` | Erro de busca | "Não sei" correto | Trecho irrelevante | Chega `sim` | Lacuna do filtro | Mediana da busca |
|---|---:|---:|---:|---:|---:|---:|---:|
| `base` | 20 | 25 | **25** | 28 | 3 | 32 | 4,0 s |
| `ingles1` | 29 (+9 p.p.) | 16 | **18 (−7)** | 34 | 6 | 21 | 4,3 s |

Em relação à `base`, 11 itens passam a funcionar e 2 deixam de funcionar.

### Regra da confirmação

| Regra | Resultado |
|---|---|
| `funciona` sobe pelo menos 8 p.p. | **cumpre:** +9 p.p. |
| "Não sei" correto não cai mais que 1 item | **não cumpre:** cai 7, de 25 para 18 |

**Decisão: a `ingles1` não entra ligada por padrão.** O código vai para o produto atrás da chave, desligado, como os critérios registram.

## Leitura

1. **A consulta em inglês melhora a busca onde o corpus tem a resposta.**
   - No `dev`: +12 itens.
   - Na confirmação: +9 p.p., com o dobro de Trechos que respondem por inteiro.
2. **Ela também tira o "não sei" de onde ele estava certo.**
   - A consulta extra traz Trechos em inglês com nota alta o bastante para passar pelo filtro em temas que o corpus não trata.
   - Na confirmação, com 55% de perguntas sem cobertura, 7 "não sei" corretos viram Trecho irrelevante.
   - No `dev`, com 13% sem cobertura, isso não apareceu.
3. **O limiar do filtro foi calibrado sem a consulta extra.** A recomendação do estudo de exploração já era recalibrar o filtro de Saúde Física (#195) depois da consulta em inglês, porque as notas do cross-encoder mudam com ela. Esse é o próximo passo: com um conjunto próprio e critérios registrados antes, sem usar esta confirmação para ajustar.
4. **Latência:**
   - a mediana da busca da `ingles1` foi 7,2 s no `dev` e 4,3 s na confirmação, nesta máquina e com carga diferente;
   - a reformulação soma cerca de 2,6 s.

## Limitações

- **Cobertura por pergunta:** no `dev`, uma pergunta de duas áreas coberta só pelas fontes de Nutrição conta como erro de busca em Saúde Física (revisão do PR #223). O viés é o mesmo nas quatro condições, então a comparação entre elas vale, mas os números absolutos de erro de busca ficam inflados.
  - **Recorte só com as 83 perguntas exclusivas de Saúde Física (informativo, depois da decisão):**

    | Condição | `funciona` | Erro de busca | "Não sei" correto |
    |---|---:|---:|---:|
    | `base` | 38 | 30 | 5 |
    | `hyde` | 46 (+8) | 22 | 5 |
    | `ingles1` | 47 (+9) | 21 | 5 |
    | `ingles3` | 44 (+6) | 24 | 5 |

    Neste recorte, o `hyde`, que não custa chamada nova ao LLM, fica a 1 item da `ingles1`. A regra foi aplicada aos 108 itens, como registrado; numa próxima rodada (com o filtro recalibrado), vale medir o `hyde` de novo.
- **Trechos cortados para os juízes:** os juízes viram os primeiros 900 caracteres de cada Trecho, como no estudo.
- **Juízes:** LLM, sem avaliação humana.
- **Sem resposta final:** mede se a informação chega à síntese, não a qualidade da resposta.
