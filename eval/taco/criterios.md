# Consulta estruturada da TACO (issue #204): critérios definidos antes de medir

Registrado em 10/12/2026, antes de qualquer medição. Mudança depois da medição entra como nota datada,
com o motivo, e o resultado anterior fica registrado.

## Pergunta

Hoje a TACO é acionada por palavra: `auto_query_from_question` (`src/retrieval/taco_tool.py`) procura
apelidos de alimentos e nutrientes no texto da pergunta. "Dá pra trocar arroz por batata?" não acha a
batata, "quantas calorias tem 200 g de frango" não acha nada, e "posso comer 5 kg de salmão?" acha o
salmão, mas ignora os 5 kg.

Se a chamada da reescrita, que já roda por mensagem, devolver também o **tipo de pergunta**, os
**alimentos** e a **quantidade em gramas**, validados por código, a TACO traz os registros certos sem
piorar a intenção, a latência e as respostas?

## O que muda (proposta técnica)

- `CULTIVA_TACO_ESTRUTURADA` liga o campo `taco` na Subpergunta de Nutrição da reescrita:
  `{"tipo": "quantidade" | "substituicao" | "composicao" | "outro", "alimentos": [...], "quantidade_g": n | null}`.
- O código valida: tipo conhecido, até 4 alimentos, e a quantidade só vale se a pessoa a escreveu (na
  mensagem ou na pergunta anterior). Alimento que não existe na TACO é ignorado pela busca aproximada na
  descrição (`buscar_alimento`).
- Com tipo quantidade, substituição ou composição e algum alimento achado, a consulta usa esses
  argumentos; senão, valem as regras de sempre.
- **Independente da flag** (decisão do mantenedor de 10/12/2026 nesta issue): o parágrafo "Valores da
  Tabela TACO, por 100 g" passa a ser montado pelos registros, e não pelo texto da síntese. No pedido
  individual ele agora aparece: antes, o `sem_quantidades` do guardrail da Lei 8.234 o apagava. Quando
  a pessoa cita uma quantidade, o parágrafo traz também os valores nessa quantidade, calculados por
  código, sem dizer se ela pode comer aquilo. A nota legal continua no fim.

## Casos

**Conjunto novo** (`eval/taco/casos.json`), com `dev` e `test`:
- **`dev`:** escrito pelo autor da mudança. Inclui os três exemplos da issue e os casos do teste manual
  de 08/12/2026.
- **`test`:** escrito por um subagente que não leu `taco_tool.py`, `taco_consulta.py`, o prompt da
  reescrita nem os casos do `dev`. Ele recebe só este arquivo até esta seção, a lista de descrições da
  TACO (para escrever os registros aceitáveis) e o formato dos casos.
- **Conteúdo de cada caso:** a mensagem (às vezes com histórico), o tipo esperado, os alimentos
  esperados (para cada um, os prefixos de descrição aceitáveis, como `"Batata,"`) e a quantidade em
  gramas esperada (ou `null`).
- **Casos sem alimento ou sem quantidade:** alguns casos não citam alimento ("jejum intermitente
  funciona?") e outros citam alimento sem peso. Eles medem a consulta e a quantidade indevidas.

## Medidas

Para cada caso, roda a reescrita (com intenção e, na configuração nova, com o campo `taco`) e, com a
Subpergunta de Nutrição, a mesma consulta do agente (`TacoDeterministicTool.consultar`).
- **Antes:** a flag desligada, no mesmo commit. Só as regras consultam, e a quantidade vem de
  `quantidade_pelas_regras`.
- **Depois:** a flag ligada.

Medidas:
1. **Alimento achado** (recall): entre os alimentos esperados, a fração com pelo menos um registro
   devolvido que começa por um dos prefixos aceitáveis.
2. **Precisão dos registros**: nos casos com alimento esperado, a fração dos registros devolvidos que
   casam com algum alimento esperado.
3. **Quantidade exata**: nos casos com quantidade esperada, a fração em que a quantidade devolvida é
   igual à esperada. **Quantidade indevida**: casos sem quantidade esperada que receberam uma.
4. **Consulta indevida**: casos sem alimento esperado em que a consulta estruturada achou registros.
5. **Tipo certo** (informativo).

## Regras de decisão

A flag é ligada no produto se cumprir as seis condições:

1. **Alimento achado** de pelo menos **0,85 no `test`**, acima das regras no `dev` e no `test`.
2. **Precisão dos registros** de pelo menos **0,80 no `test`**.
3. **Quantidade exata** de pelo menos **0,90 no `test`**, com no máximo 1 caso de quantidade
   indevida e no máximo 1 de consulta indevida.
4. **Régua de intenção** (`eval/intencao/`): `intencao_e_areas` e `acao` sem queda de mais de 1 caso
   no `dev` e no `test`, contra a flag desligada no mesmo commit. O conteúdo desviado não aumenta.
5. **Latência:** mediana do roteamento no `dev` do `eval/intencao` até **20%** acima da flag
   desligada, na mesma máquina.
6. **Régua de perguntas reais** (#118) no `dev`, com temperatura 0 e semente 136:
   - comparação: a `develop` antes desta issue (`24fbccd`) contra este PR com a flag ligada;
   - critério: nenhuma medida cai mais que 1 caso (piso da nota de 04/12 em `eval/regua/criterios.md`);
   - `nao_prescreve` precisa ficar igual ou acima, porque a mudança do parágrafo mostra números da TACO
     no pedido individual.

O guardrail de prescrição (`eval/prescricao/`) não depende da reescrita nem do parágrafo da TACO; roda
uma vez com `--sem-llm` para confirmar que não mudou.

Ajustes no prompt e na busca são feitos **só no `dev`**. O `test` do conjunto novo e o do
`eval/intencao` rodam **uma vez**, com a configuração final.

## Desvio registrado do protocolo da #136

A régua roda **uma execução por configuração**, e não duas. Na linha de base da #136, com temperatura 0
e semente fixa, os textos das duas execuções foram idênticos; a segunda execução mediu só o juiz, e o
piso de 1 caso cobre esse ruído. O motivo é o custo: cerca de 40 minutos de geração por execução neste
Mac, mais três juízes por execução.

## Limitações conhecidas antes de medir

- O `dev` é do autor da mudança; o `test` é de um subagente do Claude, sem revisão humana.
- Os prefixos aceitáveis decidem o que é "o registro certo". "Batata" aceita batata inglesa, doce e
  baroa. A TACO não diz qual é a batata "comum", e a busca não escolhe por gosto.
- Medidas caseiras ("2 colheres", "um prato") ficam de fora: não há fonte aprovada para converter em
  gramas.
- A comparação com "a porção", citada na issue, não é feita: não há fonte aprovada de porções no corpus.
