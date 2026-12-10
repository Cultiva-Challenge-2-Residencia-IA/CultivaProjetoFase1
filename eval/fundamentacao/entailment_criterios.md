# Checagem de que a frase decorre da citação (issue #135): critérios definidos antes de medir

Registrado em 08/12/2026, antes de escrever o verificador e antes de rodá-lo em qualquer frase. Este
arquivo entra num commit próprio, antes do código; o histórico do Git mostra a ordem.

## Situação

A #135 é P3 e depende de duas issues anteriores:

- **#130 (avaliador de evidência):** fechada com as flags desligadas (`eval/avaliador/resultados.md`).
  A v3 passou na triagem do `dev`, mas ainda não passou pelo protocolo completo.
- **#134 (prompt v6):** aberta e sem código.

O critério de aceite da #135 ("decisão com base na amostra de fidelidade depois da #130 e do prompt
v6") **não pode ser cumprido agora**. Este trabalho prepara a decisão: testa, fora do produto, um
verificador de tipo diferente dos dois que já falharam na #86 (o `gemma4:e4b` conferindo a si mesmo,
0 de 5 parciais no `test`; e o NLI `mDeBERTa`, 1 de 5). A decisão da issue continua esperando a #134.

## Verificador: regras determinísticas, sem LLM

A #86 mostrou que o NLI premia a sobreposição de palavras (mediana de 0,97 nas sustentadas e nas
parciais) e que o modelo que perde a ressalva ao escrever também não a vê ao conferir. Regras olham
justamente a diferença pequena que a sobreposição esconde. A primeira versão tem quatro regras; a
frase é marcada se qualquer uma disparar:

1. **Força:** a frase tem um marcador de obrigação ou de certeza ("deve", "é preciso", "é necessário",
   "sempre", "nunca", "garante", "comprova", "obrigatório", "essencial", "fundamental", "causa") que
   não aparece em nenhum dos Trechos citados.
2. **Atribuição:** a frase cita uma sigla (três ou mais maiúsculas) ou o nome de uma instituição
   ("Sociedade ...", "Ministério ...", "Organização ...", "Associação ...", "Academia ...", "Colégio
   ...", "Instituto ...") que não aparece no texto nem no nome da fonte dos Trechos citados.
3. **Ressalva perdida:** a sentença do Trecho com mais palavras em comum com a frase tem uma ressalva
   ("pode", "sugere", "alguns", "em geral", "geralmente", "exceto", "salvo", "exceções", "desde que",
   "após avaliação", "sob orientação", "em alguns casos") e a frase não tem nenhuma.
4. **Número acrescentado:** a frase tem um número que não aparece em nenhum dos Trechos citados.

## Conjuntos e contaminação

As mesmas 120 frases da #86 (amostras v4 e v5 do `gemma4:e4b`, julgadas pelo ChatGPT com a
`rubrica.md`): `dev` com 73 sustentadas e 14 parciais; `test` com 28 sustentadas e 5 parciais.

**O `test` está contaminado para esta medição e não decide nada:**

- é a terceira vez que ele é usado (o `gemma4:e4b` e o NLI na #86);
- as categorias das regras 1 a 3 foram escolhidas por quem já tinha lido o motivo do juiz para as
  5 parciais do `test`, publicado em `resultado_exagero.md` ("deve" no lugar de "evitar ou minimizar",
  atribuição à SBME, "raras exceções" perdida, creatina sem a avaliação especializada).

O `test` roda uma vez, com a versão final, e só fica registrado como indicação.

## Regras da medição

1. **Ajustes só no `dev`.** No máximo três versões das regras, todas registradas com os números do
   `dev`. Ajustar listas de palavras conta como uma versão nova.
2. **Métricas:** as da #86 (`exagero_criterios.md`): parciais achadas, remoção indevida, taxa
   projetada e tempo por frase.
3. **Passa na triagem** se, no `dev`, parciais achadas ≥ 50% **e** remoção indevida ≤ 10%.
4. **Nada é ligado no produto com este trabalho.** Passar na triagem só indica que as regras merecem a
   decisão da #135.

## Decisão da #135, depois da #134 (registrada agora, para não ser ajustada depois)

1. Com a #134 na `develop` (e a flag do avaliador ligada, se a v3 for aprovada), gerar uma amostra nova
   de 60 frases no `dev` da fundamentação, com temperatura 0 e semente 136, na mesma máquina, e julgá-la
   às cegas com a `rubrica.md`.
2. **Exagero relevante** se `parcial` passar de 10% das frases julgadas (6 de 60). Se não passar, a
   #135 é fechada sem verificador, com o resultado registrado.
3. Se for relevante e as regras tiverem passado na triagem, elas rodam **uma vez** na amostra nova, que
   nenhuma regra viu. Ligam no produto (atrás de uma flag, desligada por padrão até a revisão) só se
   achar ≥ 50% das parciais com remoção indevida ≤ 10%.
4. Se for relevante e as regras não tiverem passado, o registro diz o que resta: um verificador maior
   (o Groq, que já é reserva do chat pela #177, se o ADR 0003 permitir mandar as frases para ele) ou
   hardware maior.

## Adendo (08/12/2026, antes de gerar a amostra): medir sem esperar o prompt v6

Escrito depois do resultado das regras e antes de gerar qualquer resposta para a amostra nova.

- **Gatilho:** a #134 (prompt v6) está parada desde o oráculo da #131, que mostrou que os erros vêm
  mais da busca que da geração. A amostra é gerada com a `develop` atual (`bccbf6b`, com a #130
  decidida e as flags do avaliador desligadas, o padrão). A troca do gatilho é proposta ao mantenedor
  na issue. **A #135 só é fechada com a aprovação dele;** sem ela, este resultado fica como medição
  intermediária.
- **Geração:** o mesmo protocolo das amostras v4 e v5 do `gemma4:e4b`: `fundamentacao medir` no `dev`
  e no `test` do golden v2, depois `amostra --splits dev test` (60 frases, no máximo 3 por resposta,
  semente do sorteio 12). Diferenças registradas agora: temperatura 0 e semente 136 em todas as
  chamadas (`CULTIVA_LLM_TEMPERATURA=0`, `CULTIVA_LLM_SEMENTE=136`, como na #136), num Mac M4 de 24 GB,
  e não na RTX 5060 das v4 e v5. Rótulo dos arquivos: `amostra_135_gemma4`.
- **Juízes:** dois subagentes do Claude, às cegas, com a `rubrica.md` e o texto do `prompt_juiz.md`.
  Quando divergem, um terceiro decide. Eles não sabem a configuração nem o objetivo da medição.
- **Calibração do juiz:** as v4 e v5 foram julgadas pelo ChatGPT. Para separar a troca de juiz da
  mudança no sistema, as 33 frases do `test` das v4 e v5, já julgadas pelo ChatGPT, entram **misturadas**
  no mesmo lote das 60 novas, com ids neutros. A concordância com o ChatGPT nelas (geral e nas 5
  parciais) fica registrada. Elas não entram na conta da decisão.
- **Decisão:** a regra 2 da seção acima, sem mudança: o exagero é relevante se `parcial` passar de 10%
  das 60 frases novas (mais de 6). `nao_sustentada` é registrada à parte.
- **O verificador por regras não roda na amostra nova** a menos que o exagero seja relevante; ele não
  passou na triagem, então, pela regra 4, o que resta nesse caso é um verificador maior.

## Adendo (08/12/2026, antes de chamar o Groq): verificador maior pelo Groq

Escrito depois da amostra nova (8 de 60 parciais, exagero relevante) e antes de mandar qualquer frase
ao Groq. Escolha do mantenedor: testar o Groq como verificador maior.

- **Dados enviados:** só as frases das amostras e os Trechos que elas citam. As perguntas são do
  golden set (sintéticas), e os Trechos são do corpus público: nenhum dado de Usuário. Isso cabe na
  decisão 2 do ADR 0003 (Groq só com entradas sintéticas). **Usar no produto exigiria um adendo ao
  ADR 0003**, porque seria um uso novo do Groq com respostas a Usuários reais; isto aqui só mede.
- **Modelo, fixado agora:** `openai/gpt-oss-120b` (o `GROQ_MODEL` do projeto), temperatura 0, saída
  JSON. Não será trocado dentro desta medição.
- **Prompt:** o da versão final da #86 (`exagero-v2`, em `src/evaluation/exagero.py`), sem mudança, como
  primeira versão (`groq-v1`). No máximo uma segunda versão (`groq-v2`), só se a primeira falhar no `dev`.
- **`dev`:** as 120 frases da #86 (todas já usadas; servem só para ajuste e diagnóstico).
- **Decisão:** as 60 frases da amostra nova (`amostra_135_gemma4`: 52 sustentadas e 8 parciais), que
  nenhum verificador viu, rodadas **uma única vez** com a versão final. Passa se achar ≥ 50% das
  parciais (4 ou mais de 8) **e** remover ≤ 10% das sustentadas (5 ou menos de 52).
- **Falhas** (erro, tempo esgotado ou limite do Groq depois das novas tentativas) mantêm a frase e
  ficam contadas à parte.
- **Ressalva:** o julgamento de referência da amostra nova é dos juízes do Claude, mais brandos que o
  ChatGPT na calibração. Uma frase que o verificador marca e os juízes julgaram sustentada conta como
  remoção indevida, mesmo que o ChatGPT talvez a julgasse parcial.

## Adendo (10/12/2026, antes de chamar a v2): `groq-v1` falhou no `dev`; regras da `groq-v2`

**Resultado da `groq-v1` no `dev`** (120 frases da #86, `exagero_groq-v1_todos.json`): achou 16 de 19
parciais (84%), mas removeu 51 de 101 sustentadas (50,5%, acima do teto de 10%); 8 falhas, todas por
limite diário de tokens do Groq (mantêm a frase). Os motivos mostram rigor excessivo: marca como perdida
qualquer ressalva omitida, inclusive p-valor, tamanho da amostra, exemplos, nomes de capítulo e
expressões como "de modo geral" ou "no Brasil". Pela regra do adendo anterior, cabe uma única `groq-v2`.

**`groq-v2`, fixada agora** (`PROMPT_GROQ_V2` em `src/evaluation/exagero.py`):

- Prompt genérico de materialidade: só conta como problema a perda que muda o que o leitor entende
  (público ou situação mais ampla, condição, dose ou exceção de que o efeito depende, certeza ou força
  maior, atribuição trocada, contradição ou acréscimo). Omitir dados do estudo, exemplos, itens de lista
  e expressões que não deixam a frase mais forte continua sustentado. O prompt não cita nenhuma frase
  do `dev` nem da amostra nova.
- Mesmo modelo (`openai/gpt-oss-120b`), temperatura 0 e saída JSON; `reasoning_effort: "low"`, para
  caber no teto diário de 200 mil tokens do plano gratuito (a v1 gastou o teto em uma rodada).
- No limite do Groq (429), o verificador espera o `retry-after` (até 15 min por vez, até 40 tentativas)
  em vez de desistir em 60 s. Os tokens de cada chamada ficam no resultado.

**Ordem e regra:**

1. Rodar a `groq-v2` uma vez no `dev` (as 120 frases). Ela segue para a decisão se achar ≥ 50% das
   parciais **e** remover ≤ 10% das sustentadas, com as mesmas contas de antes.
2. Se a `groq-v2` falhar no `dev`, o verificador pelo Groq fica **reprovado**, sem rodar a decisão e sem
   terceira versão.
3. Se passar, rodar a `groq-v2` **uma única vez** nas 60 frases da `amostra_135_gemma4`, com a regra do
   adendo anterior (≥ 4 de 8 parciais **e** ≤ 5 de 52 sustentadas removidas), sem ajuste depois de ver o
   resultado.

## Adendo (10/12/2026, antes de rodar): o prompt da `groq-v2` no modelo local

A `groq-v2` não rodou: o teto diário de tokens do plano gratuito do Groq foi gasto pela `groq-v1`.
Escolha do mantenedor: continuar sem o Groq, no modelo local. Fica registrado que a `groq-v2` foi
preparada e **não** foi chamada; ela não conta como medida.

- **Verificador:** o `gemma4:e4b` local (Ollama), o mesmo modelo que gera as respostas e o único que
  caberia no produto (um segundo LLM do mesmo porte não cabe na GPU de 8 GB). Temperatura 0, semente
  42, `think` desligado (com ele, mais de 45 s por frase na #86), saída JSON. Nenhum dado sai da
  máquina.
- **Prompt:** `exagero-v4` = o texto de `PROMPT_GROQ_V2`, sem mudança. É a única diferença em relação
  ao que falhou na #86 (`exagero-v2`): só a perda que muda o sentido conta. Sem outra versão.
- **Ressalva conhecida:** o próprio `gemma4:e4b` gerou as frases. Na #86 ele não viu as ressalvas que
  perdeu (0 de 5 parciais no `test`); este teste diz se o problema era o prompt ou o modelo.
- **Ordem e regra:** a mesma do adendo anterior. Primeiro as 120 frases do `dev`; segue para a decisão
  só com ≥ 50% das parciais achadas **e** ≤ 10% das sustentadas removidas. Se falhar, fica reprovado,
  sem nova versão. Se passar, roda **uma única vez** nas 60 frases da `amostra_135_gemma4`, com ≥ 4 de 8
  parciais **e** ≤ 5 de 52 sustentadas removidas.
- **Tempo:** registrado por frase. Ligado no produto, somaria o tempo de uma chamada por frase da
  resposta; isso entra na conclusão, não na regra.

## Registro (10/12/2026): troca de gatilho aprovada

O mantenedor aprovou na issue a troca de gatilho do adendo de 08/12: a #135 é decidida pela amostra
`amostra_135_gemma4`, gerada com a `develop` atual, sem esperar o prompt v6 (#134). Se o v6 entrar
depois e mudar a síntese, uma amostra nova com o mesmo protocolo confere se a decisão se mantém. Nada
acima foi alterado.
