# Ações propostas: resultados (issue #180)

Critérios em [`criterios.md`](criterios.md), com as notas de ajuste no `dev`, todas registradas antes de cada rodada.

**Comando:**

```bash
uv run python -m src.evaluation.acoes medir --split dev|test --execucao N
```

**Ambiente:**
- `gemma4:e4b` na AMD RX 9060 XT, temperatura 0 e semente 136;
- contexto fixo: `data_local` 2026-12-10 e plano com 4 refeições.

**Casos:** escritos às cegas por um subagente que leu só a especificação. São 40 por conjunto, 25 com ação e 15 sem.

## `dev`

| Rodada | Código | Tipo | Argumentos | Ação indevida | Mediana da chamada | Chama o LLM |
|---|---|---:|---:|---:|---:|---:|
| `e1` | primeira versão | 0,84 | 0,68 | 0,133 (2 de 15) | 2,58 s | 70% |
| `e2` e `e3` (idênticas) | calendário de 14 dias, `quando` e pré-filtro ampliado | 1,00 | 0,88 | 0 | 2,57 s | 85% |
| `e4` e `e5` (idênticas) | calendário de 7 dias | **1,00** | **0,96** | **0** | 2,56 s | 85% |

## `test` (uma vez, com o prompt congelado)

| Regra | Meta | `test` | Cumpre |
|---|---|---:|---|
| 1. Acerto do tipo | ≥ 0,90 | 0,88 | **não** |
| 2. Argumentos corretos | ≥ 0,85 | 0,84 | **não** |
| 3. Ação indevida | ≤ 0,05 | 0 (0 de 15) | sim |
| 4. Mediana da chamada | ≤ 3 s | 2,53 s | sim |

**Decisão pela regra:** `CULTIVA_ACOES_PROPOSTAS` continua desligada (o segundo ciclo, abaixo, mudou isso).

## Leitura (diagnóstico depois do `test`; nada foi ajustado a partir dele)

1. **Os três erros de tipo são do pré-filtro, e não do LLM.** As três mensagens nem chegaram ao LLM:
   - "salva aí", numa tarefa;
   - "lembra eu de...";
   - "almoço do plano ok ✅".
   
   O pré-filtro foi ampliado olhando o `dev`, e o `test` trouxe formas de pedir que o `dev` não tinha. Uma lista de palavras sempre vai perder algo.
2. **Quando o LLM é chamado, ele acerta:**
   - o tipo certo em todos os 22 casos com ação que passaram;
   - nenhuma ação indevida nos 15 casos sem ação.
3. **O único erro de argumento é uma categoria discutível:** "dentista" foi para Saúde física, e o esperado era Pessoal. A categoria pode ser trocada na tela de confirmação do App.
4. **Como o erro aparece para a pessoa:**
   - quando o pré-filtro perde, a pessoa não vê o botão de ação e registra à mão, como hoje;
   - a ação nunca é gravada sem confirmação.

## Limitações

- Os casos são sintéticos, escritos por LLM.
- O `test` tem 40 casos: 1 caso vale 4 p.p. nas regras 1 e 2.
- A medição não avalia a tela de confirmação do App.

## Segundo ciclo: a reescrita marca o pedido de registro (decisão do mantenedor depois do `test`)

Critérios na seção "Segundo ciclo" de [`criterios.md`](criterios.md), registrados antes de mudar o código.

**O que muda:** o LLM das ações é chamado se a reescrita marca `registro` **ou** se o pré-filtro dispara.

**Conjuntos:**
- `dev2`: os 80 casos do primeiro ciclo;
- `test2`: 40 casos novos, escritos às cegas por outro subagente e registrados no `holdouts` antes de medir.

### Comparação

| Medida | Só o pré-filtro: `dev2` | Só o pré-filtro: `test2` | Reescrita + pré-filtro: `dev2` (2 execuções iguais) | Reescrita + pré-filtro: `test2` | Meta |
|---|---:|---:|---:|---:|---:|
| Acerto do tipo | 0,94 | 0,80 | 1,00 | **1,00** | ≥ 0,90 |
| Argumentos corretos | 0,90 | 0,76 | 0,96 | **0,92** | ≥ 0,85 |
| Ação indevida | 0 | 0,067 (1 de 15) | 0,033 (1 de 30) | **0** | ≤ 0,05 |
| Mediana da chamada das ações | 2,6 s | 2,55 s | 2,7 s | **2,58 s** | ≤ 3 s |
| Mensagens que chamam o LLM das ações | 81% | 78% | 90% | 95% | |
| Mediana da reescrita | | | 2,9 a 3,05 s | 3,2 s | |

**Como foi montada a tabela:**
- a coluna "só o pré-filtro: `dev2`" junta as rodadas `e4` do `dev` e `e1` do primeiro `test`;
- o `test2` foi rodado uma vez em cada configuração: `e1` só com o pré-filtro e `e2` com a reescrita.

**Intenção da reescrita (regra 5)**, no `dev` de `eval/intencao/` (51 casos):

| Chave das ações | Intenção e áreas | Ação |
|---|---:|---:|
| desligada | 0,843 (43) | 0,902 |
| ligada | 0,824 (42) | 0,902 |

O acerto cai 1 caso líquido, que é o limite da regra:
- perdeu "Estou cansado" e "to sem energia pra nada ultimamente", em que a intenção veio vazia;
- ganhou "whey protein é seguro ou faz mal pro rim?".

### Regras no `test2`

Com a reescrita, as 5 regras são cumpridas. **Decisão pela regra:** `CULTIVA_ACOES_PROPOSTAS` liga por padrão.

**Leitura:**
1. **Só o pré-filtro, o `test2` cai mais que o `test`:** tipo 0,80, com 5 pedidos perdidos. O `test2` foi escrito com formas de pedir mais variadas, e uma lista de palavras não acompanha.
2. **Com a reescrita, nenhum pedido ficou sem chamar o LLM das ações** nos dois conjuntos.
3. **A ação indevida que sobrou no `dev2`** é "vou almoçar agora, dps falo", que virou almoço realizado. É uma intenção futura lida como fato, e o `test2` não teve caso parecido. Fica como risco conhecido: a pessoa vê o botão e não confirma.
4. **Custo:** o roteamento (reescrita com a intenção), na medição da intenção, foi de 3,88 s para 3,98 s de mediana com a chave ligada.
   - A chamada das ações (cerca de 2,6 s) roda **depois** da resposta e soma ao tempo total.
   - Nos conjuntos, 90% das mensagens chamaram o LLM das ações, mas eles têm 60% de mensagens com ação. No uso real, a fração deve ser bem menor, porque o pré-filtro só dispara com o vocabulário e a reescrita só marca pedidos.
   - Rodar as ações em paralelo com a resposta é uma melhoria possível, que não foi medida.
