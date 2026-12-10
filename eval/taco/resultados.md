# Consulta estruturada da TACO (issue #204): resultados parciais

Registro de 10/12/2026, salvo antes do fim da medição. Critérios em `criterios.md`.

## Conjunto da TACO (`eval/taco/casos.json`), gemma4:e4b, temperatura 0, semente 136

| Medida | dev antes (regras) | dev depois | test antes (regras) | test depois | Critério (test) |
|---|---:|---:|---:|---:|---|
| Alimento achado | 0,333 (8/24) | 0,958 (23/24) | 0,393 (11/28) | **0,857** (24/28) | ≥ 0,85 e acima das regras: cumpre |
| Precisão dos registros | 0,385 | 0,977 | 0,485 | **0,870** | ≥ 0,80: cumpre |
| Quantidade exata | 0,25 (2/8) | 1,0 (8/8) | 0,375 (3/8) | **0,75** (6/8) | ≥ 0,90: **não cumpre** |
| Quantidade / consulta indevida | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | ≤ 1: cumpre |

No `dev`, a configuração passou por quatro rodadas de ajuste (`resultado_dev_depois_v1|v2|v3.json`):
campo `taco` no modelo de JSON do prompt, busca com o casamento mais completo e nome abreviado, e
alimento só se a pessoa o escreveu. Os dois erros de quantidade do `test` são continuações (T03 "e em
250 g?", T11).

## Régua de intenção (`eval/intencao/`), flag desligada × ligada no mesmo commit

| | `intencao_e_areas` | `acao` | conteúdo desviado | roteamento (mediana) |
|---|---:|---:|---:|---:|
| dev, sem a flag | 0,686 | 0,725 | 0 de 24 | 8,92 s |
| dev, com a flag | 0,549 | 0,627 | 0 de 24 | 8,55 s |
| test, sem a flag | 0,600 | 0,629 | 0 de 15 | 9,34 s |
| test, com a flag | pendente (`resultado_test_taco204_com.json`) | | | |

**Critério 4 não cumprido no `dev`:** a intenção certa caiu 7 casos. Com o prompt maior, perguntas fora
do tema ("Quem descobriu o arroz?", "quem ganhou a copa de 2002") viraram conversa social.

## Decisão parcial

A flag `CULTIVA_TACO_ESTRUTURADA` **fica desligada**: os critérios 3 e 4 não foram cumpridos. Fica no
produto, independente da flag, o parágrafo da TACO montado pelos registros (decisão do mantenedor de
10/12/2026).

## Pendente

- `test` da régua de intenção com a flag ligada (estava rodando).
- Régua de perguntas reais (#118), critério 6: adiada por decisão do mantenedor em 10/12/2026.
- Próximo passo sugerido: tirar o campo `taco` da chamada da reescrita (que piora a intenção) e
  testá-lo numa chamada própria, só quando a Subpergunta é de Nutrição, medindo a latência.

As medições rodaram no Mac, com o Ollama atendendo também outra sessão (o qwen2.5:7b ficou carregado),
o que pesa na latência e pode explicar a intenção mais baixa que a da #129 nos dois lados.
