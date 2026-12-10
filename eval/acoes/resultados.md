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

**Decisão pela regra:** `CULTIVA_ACOES_PROPOSTAS` continua desligada.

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
