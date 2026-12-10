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

## Nota de 10/12/2026: glossário ligado no produto

Depois do `dev`, o mantenedor ligou o glossário por padrão (`eval/relevancia/resultados.md`, seção 10), porque não pesa. A confirmação segue como registrada (`base` contra `ingles`, ambas sem o glossário). No `dev`, o glossário não mudou nenhum grupo, nem sozinho nem com a consulta em inglês, então a comparação vale para o produto com o glossário ligado.

## Limitações

- O `dev` já tinha sido visto na #222.
- Os juízes são LLM, sem avaliação humana. A concordância entre os dois foi de 97,1%.
- Mede se a informação chega à síntese, e não a resposta final.
- O "não sei" correto tem poucos itens no `dev` (leitura 3).
