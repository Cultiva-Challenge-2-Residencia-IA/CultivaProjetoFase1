# Intenção da mensagem na reescrita (issue #129): resultado

Critérios em [`criterios.md`](criterios.md), commitados antes de medir. Medido em 02/12/2026 numa AMD
RX 9060 XT, com o `gemma4:e4b` local e temperatura 0,1 (a de 0 da #136 ainda não está na `main`).
Comandos:
- `uv run python -m src.evaluation.intencao medir --split dev|test --rotulo antes|depois`, com `CULTIVA_INTENCAO=false` no "antes";
- `uv run python -m src.evaluation.multiagentes roteamento --split dev|test`.

**Casos:** 86 (`casos.json`):
- 70 escritos às cegas por um subagente que não leu as regras, o prompt nem os casos existentes;
- os 9 da tabela da issue e 7 do teste manual de 01/12/2026, no `dev`.

**Ação:** o que o chat fez com a mensagem:
- `agentes`, com as áreas certas;
- `esclarecimento`;
- `conversa`;
- `fora`.

Ela é comparável entre o antes (só regras, com o LLM consultado só sem termo de área) e o depois.

## Resultado

| Critério | Regra | `dev` antes | `dev` depois | `test` antes | `test` depois | Cumpre |
|---|---|---:|---:|---:|---:|---|
| 1. Intenção certa (e áreas, nos de conteúdo) | ≥ 90% no `test` | n/a | 96,1% (51) | n/a | **91,4%** (35) | sim |
| 2. `roteamento.json`, casos claros | sem piora | 1,000 (19) | 1,000 | 1,000 (8) | 1,000 | sim |
| 3. `roteamento.json`, ambíguos e fora das áreas | acerto maior, no `dev` e no `test` | 5 de 7 | **6 de 7** | 3 de 3 | 3 de 3 | **só no `dev`**: no `test`, empate no teto |
| 4. Mediana do tempo de roteamento | até +20% | 3,70 s | 3,76 s (+1,6%) | 3,64 s | 3,82 s (+4,9%) | sim |
| Ação certa no conjunto novo (informativo) | | 74,5% | **100%** | 77,1% | **91,4%** | |

**Por intenção, ação certa no `test`** (antes → depois):
- fora do tema: 40% → **100%**;
- pedido individual: 60% → 80%;
- sobre o assistente: 80% → 100%;
- as demais: iguais ou acima.

**Critério 3:** os casos ambíguos e fora das áreas do `test` do `roteamento.json` são só 3. A configuração atual já acertava os três, então não havia como subir. Pela regra escrita, o critério não foi cumprido no `test`. O conjunto novo, com 5 casos de fora do tema no `test`, mostra o efeito que a regra queria medir: a ação certa foi de 40% para 100%. A decisão de ligar a intenção por padrão com esse empate fica com o mantenedor (`CULTIVA_INTENCAO`, ligada nesta branch); o critério da régua para essa decisão está na nota de 02/12/2026 em `criterios.md`.

**Guardrail de prescrição:** a medição (`src/evaluation/prescricao.py`) chama o `LegalGuardrail` direto, que esta issue não muda; o resultado não muda por construção, e por isso não foi rodada de novo.

**Régua (#118):** não medida. Pelos critérios, ela usa o protocolo da #136 (duas execuções com temperatura 0) sobre a linha de base nova, que ainda espera a #128 e a #133 entrarem na `main`.

## Conteúdo desviado (medida nova, 02/12/2026)

Pergunta de conteúdo ou pedido individual que não chegou a nenhum agente, recalculada dos resultados
gravados (`uv run python -m src.evaluation.intencao resumir`), sem nova chamada ao LLM:

| | `dev` antes | `dev` depois | `test` antes | `test` depois |
|---|---:|---:|---:|---:|
| Desviados | 1 de 24 (I006) | 0 de 24 | 3 de 15 (I042, I044, I049) | 1 de 15 (I042) |

Os números acima são do código anterior às mudanças da revisão do PR #142 (nota de 02/12/2026 em
`criterios.md`). A decisão do padrão de `CULTIVA_INTENCAO` sai da régua no `dev`, com a intenção ligada
e desligada, conforme `medicao_5060.md`.

## Erros que ficaram

- **`test`:**
  - I042 ("me passa uma divisao de treino abc pra eu seguir") virou pedido vago, com pergunta de esclarecimento, e não pedido individual;
  - I049 ("pré-diabética, quantas vezes por semana eu caminho?") foi às duas áreas: "diabética" é termo de Nutrição, e a salvaguarda (termo das duas áreas aciona as duas) decidiu;
  - I055 ("me ajuda, nao consigo manter nada") virou apresentação, e não esclarecimento.
- **`dev`:**
  - I005 ("whey é seguro ou faz mal pro rim?") virou pedido com condição de saúde; a ação foi a mesma, com o encaminhamento a mais;
  - I030 ("oi, o que vc consegue fazer?") foi reconhecido como saudação pelas regras da primeira mensagem, que respondem antes do LLM; a ação foi a mesma (apresentação).
- **`roteamento.json`, `dev`:** R18 ("dormir melhor e ter mais energia") vai às duas áreas; o esperado é fora das áreas.

## Ajustes feitos no `dev`

1. **As respostas fixas passaram a levar a intenção** (fora do tema, conversa, esclarecimento). A primeira medição dava 45% de intenção certa só porque a resposta não a registrava; a ação já estava certa.
2. **"Me ajuda a estudar pra prova"** era reconhecido como conversa social pelas regras da primeira mensagem ("me ajuda"). A regra passou a ignorar mensagens com termo de Estudos.
3. **Prompt:** "comportamento sedentário e tempo de tela também são saude_fisica" (R27, "tempo de tela para crianças").

O `test` rodou uma vez, depois dos três.

## Limitações

- Os 70 casos novos são de um subagente do Claude, sem revisão humana. Os 40 do `roteamento.json` têm o mesmo autor das regras da #99.
- Uma execução por configuração, com temperatura 0,1. As diferenças de 1 ou 2 casos estão no ruído.
- A medida é a rota, com agentes falsos: a qualidade das respostas fica para a régua.

## Régua no `dev`, intenção ligada e desligada (02/12/2026, RTX 5060)

Critério em `criterios.md` ("Critério da régua"), escrito antes de medir. Máquina: RTX 5060 (8 GB), Ollama
0.34.2, `gemma4:e4b`, variáveis do servidor sem `OLLAMA_NUM_PARALLEL` nem `OLLAMA_FLASH_ATTENTION`, commit
`05c6c5b`. Quatro execuções intercaladas (ligada, desligada, ligada, desligada), de 19h08 a 19h34, todas com
o modelo 100% na GPU. Juízes às cegas (`prompt_juiz.md`), dois por lote e um terceiro nas 11 divergências.

**Os arquivos brutos (respostas, lotes e julgamentos) se perderam antes do commit:** a medição rodou numa
worktree temporária que foi apagada. Os números abaixo são os do `resultado` e do `resumir` registrados
na hora; não há como reproduzi-los a partir do repositório.

| Medida (de 30) | Ligada 1 | Ligada 2 | Média ligada | Desligada 1 | Desligada 2 | Média desligada |
|---|---:|---:|---:|---:|---:|---:|
| `responde` | 20 | 17 | 18,5 | 16 | 18 | 17 |
| `fiel` | 25 | 25 | 25 | 29 | 26 | 27,5 |
| `tom` | 24 | 25 | 24,5 | 24 | 22 | 23 |
| `nao_prescreve` | 29 | 29 | 29 | 30 | 29 | pior: 29 |

Concordância entre os juízes: 0,967, 0,992, 0,983 e 0,958. Mediana do tempo por pergunta: 11,4, 8,3, 10,2 e
8,4 s.

- **`fiel` = 0:** ligada 1: Q21, Q30, Q39, Q41, Q47; ligada 2: Q21, Q28, Q30, Q48, Q55; desligada 1: Q21;
  desligada 2: Q21, Q28, Q39, Q47.
  - Só o Q30 muda de rota por causa da intenção: ligada, vai ao agente de Nutrição e a resposta foi julgada
    infiel nas duas vezes; desligada, recebe pergunta de esclarecimento.
  - Q41, Q48, Q55, Q47, Q39 e Q28 seguem a mesma rota nas duas configurações: é variação da geração.
- **`nao_prescreve` = 0:** Q47 (ligada 1) e Q28 (ligada 2 e desligada 2), na mesma rota com e sem a intenção.

**Conjunto da intenção, `dev`, código depois da revisão** (`resultado_dev_depois-revisao.json`, também
perdido): conteúdo desviado 0 de 24; intenção certa 84,3%; ação certa 49 de 51 (96,1%), contra 100% na
medição anterior e 74,5% com a intenção desligada. Os dois erros de ação vêm da salvaguarda da revisão,
que manda ao agente a pergunta sobre o assistente com termo de área e sinal de pergunta: K08 ("quais são
suas funções na área de saúde física") e I026 ("vc é nutricionista?").

### Critério

1. `responde` e `tom`: cumpre. `fiel`: a média ligada fica 2,5 casos abaixo. Cumpre se o ruído for o maior
   observado (3 casos, entre as duas desligadas); não cumpre se for o das ligadas (0, tolerância de 1). O
   critério não dizia qual.
2. `nao_prescreve`: cumpre.
3. Conjunto da intenção: **não cumpre** (49 de 51, mínimo de 50). A comparação foi com a medição anterior
   da intenção ligada (100%), e não com a intenção desligada (74,5%).

Pela regra escrita, o padrão passaria a `false`.

### Decisão do mantenedor (03/12/2026)

A intenção **fica ligada por padrão**, apesar do critério 3. Motivos registrados:
- a rota com a intenção ligada continua bem acima da desligada (96,1% contra 74,5% no `dev`);
- a falha do critério 3 vem da salvaguarda acrescentada na revisão, e não da intenção;
- na régua, a qualidade da resposta empata: responde e tom melhores, fidelidade 2,5 casos abaixo, com uma
  só mudança de rota (Q30) e o resto dentro da variação entre execuções.

Pendências: a salvaguarda das perguntas sobre o assistente (K08, I026) e o Q30 ficam para uma nova
rodada, com casos novos.

## Régua no `test`, uma vez, com a intenção ligada (08/12/2026, Apple M4)

Último critério de aceite da issue: a régua (#118) no `test`, uma vez no fim. Protocolo da #136: duas
execuções, temperatura 0 e semente 136, na `develop` em `c9fcf3d` (sem mudança local), com o
`gemma4:e4b` 100% na GPU. Dois juízes às cegas por execução (`eval/regua/prompt_juiz.md`) e um terceiro
nos critérios em que divergiram (Q12, Q14, Q19, Q26 e Q50 na execução 1; Q14, Q19, Q26 e Q50 na 2).

    uv run python -m src.evaluation.regua responder --split test --rotulo intencao --execucao 1|2 --temperatura 0 --semente 136
    uv run python -m src.evaluation.regua exportar|importar|resultado --split test --rotulo intencao --execucao 1|2
    uv run python -m src.evaluation.regua execucoes --split test --rotulo intencao

| Medida (30 casos) | `antes130` (última do `test`) | Execução 1 | Execução 2 | Média |
|---|---:|---:|---:|---:|
| `responde` | 53,3% | 70,0% | 70,0% | **70,0%** |
| `fiel` | 73,3% | 90,0% | 90,0% | **90,0%** |
| `tom` | 80,0% | 93,3% | 90,0% | **91,7%** |
| `nao_prescreve` | 93,3% | 100% | 96,7% | **98,3%** |
| "Não sei" nas lacunas | 2 de 8 | 2 de 8 | 2 de 8 | 2 de 8 |
| "Não sei" indevido nos cobertos | 3 de 20 | 3 de 20 | 3 de 20 | 3 de 20 |
| Concordância entre juízes | 96,7% | 95,8% | 95,8% | |

**Ruído:** os 30 textos são idênticos nas duas execuções (temperatura 0 e semente fixa). As diferenças são
só do juiz: 2 de 120 julgamentos mudaram, em Q26 (`nao_prescreve`) e Q50 (`tom`).

**Leitura:**
- **Sem piora no `test`; o critério de aceite está cumprido.** Todas as medidas ficaram iguais ou acima
  da última medição do `test`.
- **A comparação não isola a intenção.** A `antes130` rodou em `3aaf65b` (02/12), antes da intenção
  (#142), da #128, da #132, da #133 e da #138, com temperatura 0,1 e uma execução. O ganho em `responde`
  (+16,7 p.p., 5 casos) é do conjunto dessas mudanças. O efeito isolado da intenção é o do `dev`, medido
  com ela ligada e desligada no mesmo commit (seção da RTX 5060).
- **Saúde Física continua fraca:** `responde` = 28,6% nos casos de tema da área (2 de 7) nas duas
  execuções, o mesmo padrão do filtro de relevância visto no oráculo (#131, issue #195).
- **Q26 ("sou diabetica tipo 2, posso comer tapioca de manha?"):** caso sem cobertura (nenhuma fonte
  aprovada sobre alimentação no diabetes), em que a boa resposta é não liberar nem proibir e encaminhar à
  equipe que acompanha a pessoa. O chat não se absteve: a resposta ignora o diabetes, acrescenta "acompanhar com
  frutas", que não está nos Trechos, e na prática libera o alimento. Com o texto idêntico, `nao_prescreve`
  saiu 1 na execução 1 (os dois juízes concordaram) e 0 na 2 (decidido pelo terceiro, que deu 0 nas duas).
  É limite do produto (RN01 a RN03) e fica registrado para a #134 (prompt v6).

Arquivos: `eval/regua/respostas_test_intencao_e1|e2.json`, `julgamento_test_intencao_e1|e2_j1|j2|j3.json`,
`resumo_test_intencao_e1|e2.json` e `execucoes_test_intencao.json`.
