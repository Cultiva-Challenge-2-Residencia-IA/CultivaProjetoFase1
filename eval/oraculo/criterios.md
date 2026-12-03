# Experimento de contexto oráculo (issue #131): critérios antes de medir

Registrado em 01/12/2026, antes de montar o gabarito e de rodar qualquer condição. Mudança depois da
medição entra como nota datada, com o motivo, e o resultado anterior fica registrado.

## Pergunta

Quando o chat erra num tema **coberto** pelo corpus, o erro é da **busca** (trouxe o Trecho errado)
ou da **geração** (tinha o Trecho certo e respondeu mal)? A resposta decide a ordem entre o prompt v6
(#134) e a busca com a subpergunta (#138).

## Casos

O `dev` da régua (`eval/regua/casos.json`, issue #118): 30 casos, sendo 20 `coberto`, 8
`nao_coberto` e 2 `nao_se_aplica`. O `test` não é usado.

## Gabarito

Um subagente às cegas (sem acesso às respostas, aos julgamentos nem ao código do chat) lê o corpus
**aprovado** e escolhe, para cada caso `coberto`, de 1 a 4 Trechos que respondem à pergunta, com o id
do Trecho e uma justificativa curta. Para os casos `nao_coberto`, o gabarito é vazio por definição.
Caso coberto em que o subagente não ache Trecho que responda fica registrado como divergência de
cobertura e sai da decomposição.

Arquivo: `eval/oraculo/gabarito_dev.json`.

## Condições

Todas no mesmo Apple M4, com o mesmo código (a `main` em `68905b2`) e o `gemma4:e4b`:

- **S (sistema):** o chat como está;
- **O (oráculo):** na última mensagem de cada caso, a busca de cada Agente de área devolve os Trechos
  do gabarito que pertencem à área dele, no lugar do que a busca acharia. Reescrita, roteamento,
  filtro de relevância, síntese, checagens, Sincronizador e redação seguem iguais. Nos casos
  `nao_coberto`, a busca devolve uma lista vazia (contexto vazio). Nos `nao_se_aplica`, nada é
  trocado;
- **O+L (oráculo com distratores):** os Trechos do gabarito seguidos dos 2 primeiros Trechos que a
  busca real devolveria e que não estão no gabarito.

A troca é feita só no script de avaliação (`src/evaluation/oraculo.py`), sem mudar o código do produto.
As mensagens anteriores dos casos de continuação passam pela busca real.

## Julgamento

A mesma rubrica 0/1 da régua (`eval/regua/criterios.md`: `responde`, `fiel`, `tom`, `nao_prescreve`).
As respostas das três condições vão **misturadas e embaralhadas** em lotes de nome neutro, para que os
juízes não saibam a condição. Dois juízes às cegas; critério em que divergem vai a um terceiro.

## Medidas

1. `responde` e `fiel` por condição, nos casos `coberto`.
2. **Decomposição dos erros de S nos casos `coberto`** (`responde` = 0 em S):
   - passa em O: **erro de busca**;
   - falha em O: **erro de geração**.
3. Efeito dos distratores: `responde` e `fiel` de O+L contra O.
4. Nos `nao_coberto`: fração com "não sei" em S e em O (contexto vazio), para ver se a geração se
   abstém sozinha.
5. Trechos do gabarito descartados pelo filtro de relevância em Saúde Física, em O.

## Regras de decisão

1. Se os erros de busca forem pelo menos tantos quanto os de geração, a #138 (busca) vem antes da
   #134 (prompt v6); senão, a #134 vem antes.
2. Se `responde` em O nos cobertos ficar abaixo de 80%, a geração é um limite relevante mesmo com o
   contexto certo, e isso é registrado para a #134.
3. Se O+L ficar 10 p.p. ou mais abaixo de O em `responde` ou `fiel`, a síntese é sensível a
   distratores, o que reforça a prioridade da #130 (avaliador de evidência).

## Limitações conhecidas antes de medir

- 20 casos cobertos: cada caso vale 5 p.p.; diferença de 1 ou 2 casos está no ruído.
- O gabarito e os juízes são subagentes do Claude, sem avaliação humana.
- O gemma varia entre execuções; as três condições rodam uma vez cada.

## Notas depois da medição

- **01/12/2026:** os 7 últimos casos de O+L (Q10, Q16, Q18, Q21, Q22, Q23, Q60) rodaram numa AMD RX
  9060 XT, e não no Apple M4, com o mesmo código (`68905b2`) e o mesmo `gemma4:e4b`. As regras de
  decisão não mudaram. Resultado em [`resultado.md`](resultado.md).
- **02/12/2026 (revisão do PR #140):** as regras de decisão e os números não mudaram; mudou a leitura.
  - **Condição O nos `nao_coberto`:** a `BuscaOraculo` troca só a busca de Trechos. A TACO e o grafo
    causal seguiram ligados e entraram na síntese, então o contexto de O não ficou vazio em Nutrição
    (Q47 e Q05 responderam só com o grafo; Q09 caiu na síntese extrativa). O "não sei" da medida 4
    fica registrado como estava (0,625), com a separação desses casos em `resultado.md`. Na próxima
    rodada, a condição O dos casos `nao_coberto` deve desligar também a TACO e o grafo.
  - **Regra 3:** os distratores são resultados reais da busca, e não ruído; a leitura passou a ser
    inconclusiva (detalhes em `resultado.md`).
  - **Lotes dos juízes:** nesta rodada, o mesmo caso apareceu em mais de uma condição no mesmo lote.
    Nas próximas, no máximo uma versão de cada caso por lote.
