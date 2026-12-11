# Combinações da busca de Saúde Física: resultados (issue #228)

Critérios em [`criterios.md`](criterios.md), registrados antes de gerar as consultas.

**Comando:**

```bash
uv run python -m src.evaluation.busca_saude_fisica gerar|buscar|lotes|importar|relatorio --conjunto dev
```

**Ambiente:** `gemma4:e4b` na AMD RX 9060 XT, temperatura 0 e semente 136. As consultas foram geradas uma vez (`consultas_dev.json`), e todas as condições usam as mesmas.

## `dev` (10/12/2026)

**Julgamento:**
- 712 pares (pergunta, Trecho) do top-4 das 6 condições;
- dois juízes às cegas, em 12 lotes misturados;
- divergência em 21 pares (2,9%), decididos por um terceiro juiz (`juiz/`).

**Limiar por condição:** calibrado pela regra dos critérios. O piso de "não sei" correto é 4: a `base` tem 5 com o limiar do produto (0,0878), menos 1. O resultado está em `limiares_dev.json`.

| Condição | Limiar | `funciona` | "Não sei" correto | Erro de busca | Ganhou / perdeu `funciona` (contra a `base` no limiar do produto) |
|---|---:|---:|---:|---:|---|
| `base` no limiar do produto (0,0878) | 0,0878 | 41 | 5 | 52 | |
| `base` | 0,07 | 42 | 4 | 51 | +1 / −0 |
| `glossario` | 0,07 | 42 | 4 | 51 | +1 / −0 |
| `ingles` | 0,08 | **59** | 4 | 34 | +19 / −1 |
| `hyde` | 0,07 | 49 | 4 | 44 | +9 / −1 |
| `glossario+ingles` | 0,08 | **59** | 4 | 34 | +19 / −1 |
| `glossario+hyde` | 0,07 | 50 | 4 | 43 | +10 / −1 |

Arquivos: `relatorio_dev.json` e `relevancia_dev.json`.

## Regras no `dev`

A regra 1 compara com a `base` no limiar dela (42).

| Regra | `glossario` | `ingles` | `hyde` | `glossario+ingles` | `glossario+hyde` |
|---|---|---|---|---|---|
| 1. `funciona` +8 | não (+0) | sim (+17) | não (+7) | sim (+17) | sim (+8) |
| 2. "Não sei" correto cai no máximo 1 | sim | sim | sim | sim | sim |
| 3. Erros não sobem | sim | sim | sim | sim | sim |

**Escolha:**
- `ingles` e `glossario+ingles` empatam em 59;
- `glossario+hyde` fica a 9 itens, longe dos 3 que dariam preferência ao custo menor;
- no empate, fica a mais barata: **`ingles`, com limiar 0,08**.

Ela vai para a confirmação, uma vez, com o mantenedor, contra a `base` no limiar dela.

## Leitura

1. **O glossário não muda nada nas 108 perguntas reais.** Os grupos são idênticos aos da `base`, sozinho e junto da consulta em inglês. O mesmo vale com o HyDE, salvo 1 item. Isso confirma o que a gíria nova mostrou (`eval/relevancia/resultados.md`, seção 10): nas perguntas como as pessoas escrevem, o nome de aparelho quase nunca é a única pista.

2. **A consulta em inglês repete o ganho da #222:** `funciona` de 42 para 59, e erros de busca de 51 para 34.
   - O HyDE ganha menos (49), sem chamada nova ao LLM.
   - Somar o glossário ao HyDE muda 1 item.

3. **O `dev` quase não mede o "não sei".**
   - Só cerca de 8 dos 108 itens podem dar "não sei" correto em algum limiar. Por isso a regra 2 é fácil de cumprir aqui.
   - Na confirmação da #222, a consulta em inglês tirou 7 "não sei" corretos (25 para 18), com o limiar do produto.
   - Agora o limiar escolhido é **mais baixo** (0,08, contra 0,0878), o que deixa passar mais Trechos.
   - O conjunto de confirmação desta issue tem 27 perguntas sem cobertura. **É ali que a decisão se ganha ou se perde.**

4. **Informativo, fora da regra:** o mesmo julgamento, aplicado a outros limiares (`funciona` / "não sei" correto).

| Condição | 0,05 | 0,07 | 0,08 | 0,0878 (produto) | 0,10 | 0,12 | 0,15 |
|---|---|---|---|---|---|---|---|
| `base` | 44 / 1 | 42 / 4 | 41 / 4 | 41 / 5 | 38 / 6 | 35 / 8 | 29 / 8 |
| `ingles` | 64 / 0 | 59 / 3 | 59 / 4 | 58 / 5 | 55 / 6 | 48 / 7 | 41 / 8 |
| `hyde` | 52 / 1 | 49 / 4 | 48 / 4 | 48 / 5 | 44 / 6 | 40 / 8 | 33 / 8 |

   No limiar do produto, `ingles` tem 58 e 5, contra 41 e 5 da `base`: o mesmo ganho, sem perder "não sei" no `dev`. Usar o limiar do produto na confirmação, em vez do calibrado, seria uma mudança da regra registrada, e a decisão é do mantenedor, **antes** de rodar a confirmação.

5. **Latência:**
   - a chamada de `reformular` (consulta em inglês) tem mediana de 2,65 s;
   - a reescrita, que já existe e traz o trecho hipotético do HyDE, tem 4,23 s;
   - as medianas de busca por condição (`relatorio_dev.json`) **não são comparáveis**: as condições rodaram em sequência, com cache aquecido em umas e não em outras (o `glossario`, por exemplo, deu 0,06 s).

## Confirmação (10/12/2026, uma vez, com o mantenedor)

**Conjunto:** 100 perguntas novas (`perguntas_confirmacao.json`):
- 31 com cobertura;
- 42 com cobertura parcial;
- 27 sem cobertura.

**Geração e julgamento:**
- consultas geradas uma vez;
- 685 pares julgados às cegas por dois juízes, com 20 divergências (2,9%) decididas por um terceiro;
- limiares do `dev` (`limiares_dev.json`).

| Condição | Limiar | `funciona` | "Não sei" correto | Erro de busca |
|---|---:|---:|---:|---:|
| produto hoje (`base` no limiar do produto) | 0,0878 | 46 | **12** | 27 |
| `base` | 0,07 | 46 | 7 | 27 |
| `glossario` | 0,07 | 46 | 7 | 27 |
| `ingles` (escolhida) | 0,08 | **58** | 6 | 15 |
| `hyde` | 0,07 | 51 | 7 | 22 |
| `glossario+ingles` | 0,08 | 57 | 6 | 16 |
| `glossario+hyde` | 0,07 | 51 | 7 | 22 |

**Regra registrada**, `ingles` contra a `base`, cada uma com o limiar do `dev`:
- `funciona` +12 p.p. (46 para 58): **cumpre** (pede +6);
- "não sei" correto 7 para 6: **cumpre** (cai no máximo 1).

**Contra o produto de hoje** (a `base` no limiar 0,0878), o "não sei" correto **cai de 12 para 6**.
- A regra compara com a `base` no limiar dela. A calibração no `dev`, que tem poucos "não sei", baixou também o limiar da `base` (0,0878 para 0,07), e ela sozinha já perde 5 "não sei" corretos sem ganhar nenhum `funciona`.
- A regra cumpre na letra, mas não protege o que pretendia proteger. É a mesma falha da #222, agora mascarada pela comparação.

**Informativo, fora da regra** (`funciona` / "não sei" correto). Escolher um limiar a partir desta tabela seria ajustar na confirmação, e não vale para decidir.

| Condição | 0,07 | 0,08 | 0,0878 | 0,10 | 0,12 |
|---|---|---|---|---|---|
| `base` | 46 / 7 | 46 / 10 | 46 / 12 | 44 / 12 | 41 / 15 |
| `ingles` | 60 / 4 | 58 / 6 | 57 / 8 | 53 / 11 | 49 / 13 |
| `hyde` | 51 / 7 | 51 / 9 | 50 / 11 | 47 / 11 | 44 / 14 |

**Leitura:**
1. **A consulta em inglês ganha de novo, pela terceira vez:** erros de busca de 27 para 15, sem perder nenhum `funciona` da `base`.
2. **O custo continua no "não sei":** com qualquer limiar, a consulta em inglês deixa passar mais Trechos em perguntas sem cobertura.
3. **O glossário não muda nada aqui**, como no `dev`.
4. **O HyDE ganha 5**, quase sem custo no "não sei" (11 contra 12 no limiar do produto).

**Decisão do mantenedor (10/12/2026):**
- a consulta em inglês **não liga**;
- o critério tinha uma falha: o piso de "não sei" comparava com a `base` recalibrada no `dev`, e não com o produto;
- num ciclo novo, com conjunto novo, a consulta em inglês será testada com o piso contra o produto e um limiar mais alto, escolhido no `dev`;
- este conjunto de confirmação já foi usado e não serve para escolher limiar.

## Nota de 10/12/2026: glossário ligado no produto

Depois do `dev`, o mantenedor ligou o glossário por padrão (`eval/relevancia/resultados.md`, seção 10), porque não pesa. A confirmação segue como registrada (`base` contra `ingles`, ambas sem o glossário). No `dev`, o glossário não mudou nenhum grupo, nem sozinho nem com a consulta em inglês, então a comparação vale para o produto com o glossário ligado.

## Nota de 11/12/2026: consulta principal nas perguntas de mais de uma área

Nos números acima, a busca, o filtro e a consulta em inglês usaram a frase da pessoa em todas as perguntas. O chat, em pergunta de mais de uma área, usa a Subpergunta de Saúde Física. A avaliação passou a chamar a mesma função do chat (`pergunta_da_busca`) e grava `varias_areas` ao gerar as consultas; as consultas já gravadas continuam valendo como a frase da pessoa, e os números publicados não foram refeitos.

## Limitações

- O `dev` já tinha sido visto na #222.
- Os juízes são LLM, sem avaliação humana. A concordância entre os dois foi de 97,1%.
- Mede se a informação chega à síntese, e não a resposta final.
- O "não sei" correto tem poucos itens no `dev` (leitura 3).
