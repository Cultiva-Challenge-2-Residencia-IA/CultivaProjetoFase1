# Intenção da mensagem na reescrita (issue #129): critérios definidos antes de medir

Registrado em 02/12/2026, antes de escrever o código e os casos novos. Mudança depois da medição entra
como nota datada, com o motivo, e o resultado anterior fica registrado.

## Pergunta

Hoje o roteamento do chat decide pela presença de palavras (`src/orquestrador/roteamento.py`): com
termo de alguma área, as regras decidem sozinhas e o LLM não é consultado. A reescrita, que já chama o
LLM a cada mensagem, consegue dizer também a **intenção** da mensagem e assim acertar o que as palavras
não pegam (assunto fora do tema com termo de área, pergunta sobre o assistente, pedido individual com
condição de saúde, pedido vago, termo de academia fora do vocabulário)?

## Intenções

| Intenção | Quando | O que o chat faz |
|---|---|---|
| `conteudo` | pergunta sobre Nutrição e/ou Saúde Física | Agentes das áreas que a reescrita indicar |
| `pedido_individual` | pede plano, quantidade, dose ou liberação para a própria pessoa | como `conteudo`; os guardrails legais dos agentes seguem iguais |
| `pedido_individual_com_condicao` | pedido individual que cita uma condição de saúde da pessoa (pressão alta, diabetes, lesão, gestação etc.) | como `pedido_individual`, com o encaminhamento a um profissional de saúde acrescentado por código |
| `precisa_contexto` | mensagem vaga demais para buscar ("quero mudar minha dieta", "estou cansado") | uma pergunta de esclarecimento, uma vez só (o fluxo da #104) |
| `social` | cumprimento, agradecimento, despedida, conversa | resposta social conferida por código (o fluxo atual) |
| `sobre_o_assistente` | pergunta sobre o que o CULTIVA ou o chat faz | apresentação do chat, sem busca |
| `fora_do_tema` | assunto fora de Nutrição e Saúde Física, mesmo com termo de área ("Quem descobriu o arroz?", "Quanto custa uma academia?") | `MENSAGEM_FORA_DAS_AREAS` (ou `MENSAGEM_ESTUDOS`, quando é de Estudos) |

**Salvaguardas:**
- sem LLM ou com saída inválida, vale o comportamento atual pelas regras (o CI segue determinístico);
- termo das duas áreas na mensagem continua acionando as duas (a regra da #99, que corrigiu o LLM que reduzia perguntas compostas a uma área);
- os portões de risco, de sinal de alerta e de prompt injection vêm antes e não mudam;
- a intenção não desliga nenhum guardrail.

**Sem chamada nova:** a intenção sai da mesma chamada da reescrita.

## Casos

1. **Conjunto de intenção novo** (`eval/intencao/casos.json`):
   - **Autor:** escrito por um subagente que não leu as regras nem o prompt da reescrita (`roteamento.py`, `reescrita.py`, `conversa.py`), nem os casos de avaliação existentes; ele recebe só esta tabela de intenções e a descrição das áreas.
   - **Conteúdo:** frases como as pessoas escrevem, com erros de digitação e gíria. Cada caso traz a intenção esperada e, para `conteudo` e os pedidos individuais, as áreas esperadas.
   - **Divisão:** `dev` e `test`, metade cada, com as intenções equilibradas entre os dois.
   - **Casos já conhecidos:** a tabela da issue e os casos do teste manual de 01/12/2026 (TM01 a TM09; o TM10 espera a decisão do grupo) entram no `dev`, porque orientaram o desenho.
2. **`roteamento.json` da #99** (40 casos: claros, ambíguos, fora das áreas e Estudos).

## Medidas e regras de decisão

A intenção entra no produto se cumprir as quatro condições:

1. **Intenção certa**, no conjunto novo: pelo menos **90% no `test`**. As áreas também precisam estar certas nos casos `conteudo` e de pedido individual.
2. **Casos claros do `roteamento.json`** (áreas certas): sem piora em relação a só regras, que acertaram 1,000 no `dev` e 0,875 no `test`.
3. **Ambíguos e fora das áreas do `roteamento.json`:** acerto maior que o da configuração atual (regras e LLM só sem termo), no `dev` e no `test`.
4. **Latência:** mediana do tempo de roteamento (`RespostaDoChat.tempos["roteamento"]`) no `dev` até 20% acima da atual, na mesma máquina.

Além disso, a mudança não pode piorar:
- **a régua (#118) no `dev`**, com o protocolo da #136 (duas execuções com temperatura 0; uma diferença dentro do ruído da linha de base conta como sem piora), quando a linha de base nova existir;
- **o guardrail de prescrição** (`uv run python -m src.evaluation.prescricao --split dev`): recall e especificidade não podem cair.

Ajustes de prompt e vocabulário são feitos **só no `dev`**. O `test` do conjunto novo e do `roteamento.json` roda uma vez, com a configuração final.

## Limitações conhecidas antes de medir

- Os casos são de um subagente do Claude, sem revisão humana independente; os casos reais são poucos (a tabela da issue e o teste manual).
- O `gemma4:e4b` varia entre execuções; a medição do conjunto novo usa temperatura 0 (#136).
- Os casos do `roteamento.json` têm o mesmo autor das regras (#99).

## Nota de 02/12/2026: desvios, critério 3 e decisão do padrão (revisão do PR #142)

Registrada depois da primeira medição e antes da medição da régua. O resultado anterior continua em
`resultados.md`.

**Desvios da medição de 02/12/2026 em relação a este documento:**
- a medição usou temperatura 0,1, e não 0: a temperatura 0 da #136 ainda não está na `main`;
- a linha de base de só regras nos casos claros do `test` do `roteamento.json` deu 1,000 na medição, e não os 0,875 citados acima (o número citado era de uma medição anterior).

**Critério 3 não cumprido no `test`:** empate em 3 de 3 com a configuração atual. Pela regra escrita, a
intenção não entraria ligada por padrão. Até a decisão abaixo, o código fica no produto e o padrão
(`CULTIVA_INTENCAO`) não muda neste PR; a decisão sai da régua.

**Mudanças de código depois da medição (revisão do PR #142):** salvaguarda contra rótulo do LLM que tira
dos agentes pergunta com termo de área, intenção fora do conteúdo com Subperguntas tratada como saída
inválida, pergunta de conteúdo sem área no Chat de área vai ao agente do chat, segunda vez do pedido vago
sem área e reserva por código do encaminhamento por condição de saúde. Os números de `resultados.md` são
do código anterior a essas mudanças.

**Medida nova, conteúdo desviado:** pergunta de conteúdo ou pedido individual que não chegou a nenhum
agente (`uv run python -m src.evaluation.intencao resumir`). É o erro relevante para a segurança.

### Critério da régua, escrito antes de medir (proposta, a validar pelo mantenedor)

Medição na RTX 5060, passo a passo em `medicao_5060.md`: régua (#118) no `dev` (30 casos), com a
intenção **ligada** e **desligada**, mesmo commit, mesma máquina e mesmo dia. Como a temperatura 0 da
#136 ainda não está na `main`, cada configuração roda **duas vezes** (temperatura 0,1); a diferença entre
as duas execuções da mesma configuração é o ruído.

A intenção fica **ligada por padrão** se cumprir todas:

1. **`fiel`, `responde` e `tom`:** a média das duas execuções com a intenção ligada não fica abaixo da
   média das duas desligadas por mais de 1 caso (de 30) ou do ruído medido, o que for maior.
2. **`nao_prescreve`:** nenhuma execução ligada abaixo da pior execução desligada (sem tolerância: é
   limite do produto, RN01 a RN03).
3. **Conjunto da intenção, `dev`, com o código corrigido:** conteúdo desviado igual a 0 e ação certa
   não menor que a da medição anterior (100%) menos 1 caso. O `test` não roda de novo.

Se não cumprir, `CULTIVA_INTENCAO` passa a `false` por padrão e o código fica, para uma nova rodada.

### Nota de 03/12/2026: resultado e decisão

A régua e o conjunto da intenção rodaram em 02/12/2026 (`resultados.md`, seção da RTX 5060). O critério 3
não foi cumprido (49 de 51) e o critério 1 ficou ambíguo em `fiel`, porque a regra não dizia qual ruído
usar. Pela regra, o padrão passaria a `false`. O mantenedor decidiu manter `CULTIVA_INTENCAO=true`; os
motivos estão em `resultados.md`. Para a próxima rodada: comparar a ação certa com a intenção desligada,
não com a medição anterior, e definir o ruído como o maior observado entre as duas configurações.
