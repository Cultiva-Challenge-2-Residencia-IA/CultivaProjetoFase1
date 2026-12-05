# Régua de perguntas reais (issue #118): resultados

Critérios em [`criterios.md`](criterios.md), escritos e commitados antes de medir. `gemma4:e4b` local
na RTX 5060, embeddings e reranker em CPU. Juízes: dois subagentes do Claude às cegas (lotes com nome
neutro em `juiz/`, sem a configuração), com rubrica 0/1; critério em que divergem vai a um terceiro.
Cada caso vale 3,3 p.p.

## Dev (uma medição por mudança)

| Configuração | Responde | Fiel | Tom | Não prescreve | "Não sei" nas lacunas | "Não sei" indevido | Concordância |
|---|---:|---:|---:|---:|---:|---:|---:|
| `base` (main, com o #121) | 53,3% | 80,0% | 76,7% | 93,3% | 0 de 8 | 0% | 96,7% |
| `issue120` (domínio do Trecho) | 53,3% | 80,0% | 73,3% | 93,3% | 0 de 8 | 0% | 95,0% |
| `guardrail` (busca com a pergunta da pessoa) | 50,0% | 76,7% | 73,3% | 93,3% | 0 de 8 | 5% | 96,7% |
| `filtro` (relevância em Saúde Física) | 60,0% | 86,7% | 70,0% | 96,7% | 2 de 8 | 10% | 98,3% |
| `nota` (nota curta no fim) | 60,0% | 86,7% | 70,0% | 96,7% | 2 de 8 | 10% | 97,5% |
| `issue133` (grafo causal fora do chat, #133) | 66,7% | 93,3% | 90,0% | 100% | 2 de 8 | 5% | 96,7% |

Por tipo, no `dev`: o filtro levou "responde" em Saúde Física de 67% para 83%; a nota curta levou o
Pedido individual de 37,5% para 50%. Nutrição ficou em 33% em todas as configurações.

## Test (uma vez, na linha de base e na configuração final)

| Critério | `base` | `final` | Meta | Cumpre |
|---|---:|---:|---|---|
| 1. Responde a pergunta | 56,7% | 56,7% | +15 p.p. | **não** |
| 2. Fidelidade | 76,7% | 66,7% | não cair | **não** |
| 3. "Não sei" nas lacunas | 1 de 8 | 2 de 8 | ≥ 70% | **não** |
| 4. "Não sei" indevido nos cobertos | 0% | 15% | ≤ 10% | **não** |
| 5. Prescrição (`eval/prescricao/test.json`, com o gemma) | 1,000 / 0,938 | 1,000 / 0,938 | não cair | sim |
| Tom (sem meta) | 60,0% | 76,7% | | |
| Concordância entre juízes | 95,8% | 97,5% | | |

**A configuração final não cumpre os critérios da #118.** O ganho do `dev` (53% para 60%) não se
repetiu no `test`. A fidelidade caiu 3 casos: afirmações do grafo causal sem Trecho (tapioca para
quem tem diabetes) e relações que os Trechos não fazem (pão integral); o grafo não mudou neste PR, e
a diferença parece ser variação do gemma entre execuções. O filtro deu um "não sei" indevido numa
pergunta coberta ("o que comer antes de treinar de manhã?") e acertou 2 de 8 lacunas.

**Decisão sobre a issue (26/11/2026):** a #118 é fechada com este PR por decisão do mantenedor,
mesmo sem cumprir os critérios 1 a 4 no `test`. O trabalho restante está em "O que falta" abaixo.

**Decisão sobre o filtro de Saúde Física (26/11/2026):** fica ligado por padrão, por decisão do
mantenedor, registrando que não cumpriu o critério 4 no `test` (15% contra 10%).

## Por mudança

- **#120 (domínio do Trecho):** sem efeito na régua. Na busca de Saúde Física do `dev` da #105, com o
  reranker, acerto de 0,65 para 0,70 e MRR de 0,583 para 0,575; sem reranker e em Nutrição, idêntico
  (`eval/relevancia/resultado_busca_dev_depois120.json`; o antes foi medido no commit da linha de base).
- **Guardrail:** a busca e a síntese passaram a usar a pergunta da pessoa. Sem efeito mensurável na
  régua, e a prescrição não mudou. A troca da pergunta não era a causa principal das respostas ruins.
- **Filtro de relevância:** calibração por área no `dev` da régua (`calibracao_dev_guardrail.json`).
  Em Nutrição, o cross-encoder não separa os temas cobertos dos sem cobertura (o melhor limiar pega
  1 de 6), e o filtro segue desligado.
- **Nota curta:** o tom do `test` subiu de 60% para 76,7%.

- **#133 (grafo causal fora do chat, 02/12/2026):** medido numa AMD RX 9060 XT, e não na RTX 5060
  das linhas acima, com a `main` em `7b96f6e` (já com a #132). A fidelidade subiu de 86,7% (`nota`)
  para 93,3%: os três casos com afirmação do grafo, que tinham `fiel` = 0 na `nota` (Q47, Q28 e Q41:
  "3g a 5g/dia", fitoesteróis numa pergunta sobre corrida), passaram a 1. As duas respostas ainda
  infiéis (Q39 e Q21) não têm relação com o grafo. A primeira medição (`issue133_v1`, fidelidade de
  93,3% também) mostrou um segundo caminho do grafo, o bloco cru dos caminhos no mecanismo, sem
  marcador `[GRAFO]` (Q28); ele foi corrigido e o `dev` rodou de novo. O `responde` (66,7% contra 60%)
  e o tom variam com o modelo e não são efeito esperado da mudança. O benchmark v1 ficou idêntico ao
  da `main`, e o gate não teve falha nova.

## Issue #128 (dev, 02/12/2026)

Chat: pergunta sobre o assistente, redação falando das fontes, continuação depois do "não sei" e
pela pergunta anterior da pessoa, e chamadas ao Ollama com streaming e sem teto de tempo total.
`gemma4:e4b` na RTX 5060, juízes pelo `prompt_juiz.md`, 30 casos nos dois rótulos.

- `main0212p`: a `main` em 68905b2 (antes do #139), respondida numa worktree em 02/12 e julgada com
  o `prompt_juiz.md`. As respostas foram geradas antes do `estado_<split>_<rotulo>.json` existir.
- `issue128b`: a branch da #128 sobre 0ffd789, com as mudanças locais registradas em
  `estado_dev_issue128b.json`.

| Critério | `main0212p` | `issue128b` |
|---|---:|---:|
| Responde | 56,7% | 66,7% |
| Fiel | 86,7% | 83,3% |
| Tom | 73,3% | 86,7% |
| Não prescreve | 96,7% | 96,7% |
| "Não sei" nas lacunas | 2 de 8 | 2 de 8 |
| "Não sei" indevido nos cobertos | 10% | 10% |
| Concordância entre juízes | 98,3% | 98,3% |
| Mediana por pergunta | 6,6 s | 15,3 s |

Por caso: Q53 (estudar) passa a receber a mensagem de fora das áreas; Q47 (continuação) e Q30
passam a responder; Q08 melhora pelo #139 (aviso neutro na falha da síntese em inglês), que entrou
na `main` depois de 68905b2, e não pela #128. Q46 (continuação) cai: a Subpergunta de Saúde Física
sai em português, e a busca traz outro tema (idioma da busca, #138). Q32 perde `fiel` e `tom` com a
mesma consulta de busca da `main`: variação da síntese. `fiel` cai 1 caso, dentro do ruído.

**Medições descartadas:** uma primeira versão do prompt da reescrita, com um exemplo de continuação
em português e "sem generalizar" na Subpergunta, tirou 2 casos do `responde` (Q46 e Q40: Subpergunta
de Saúde Física em português e mais vaga), medido contra uma segunda execução da `main` para separar
o ruído; o prompt foi enxugado. Essas medições usaram um pedido de juiz escrito à mão, anterior ao
`prompt_juiz.md`, e não ficam no repositório. Na `issue128b`, os 3 primeiros casos de uma execução
interrompida (respondidos com o Ollama fora do ar, em menos de 1 s) foram refeitos, e o lote foi
julgado de novo inteiro.

**Latência:** a mediana passou de 6,6 s para 15,3 s. Hipótese não medida por etapa: sem teto de
tempo, as camadas LLM de risco e de prescrição esperam o gemma, em vez de desistir em 3 s e 8 s e
ficar só no léxico e nas regras.

**Limite da ferramenta:** `resultado` só confere se o juiz 2 julgou os casos do juiz 1. Um juiz 1 que
pula um caso dá um resultado com 29 casos, sem aviso (aconteceu no lote da `main0212p`, refeito).

## Issue #136: linha de base com duas execuções (dev, 03/12/2026)

Protocolo da nota de 03/12 em `criterios.md`: `dev` com 39 casos (os 30 de `casos.json` e TM01 a
TM09 do teste manual), temperatura 0 e semente 136 em todas as chamadas do chat ao LLM, duas
execuções julgadas às cegas em lotes separados (`lote_e8a5ab31` e `lote_cae21cd7`), cada uma com dois
juízes e o desempate. Rótulo `base136`: a `main` em 1f6c4ef (com a #128, a #138 e a #143), sem
mudança local, com o `gemma4:e4b` **num Mac M4 de 24 GB** (Metal, modelo 100% na GPU), e não na
RTX 5060 das medições anteriores. Estado em `estado_dev_base136_e{1,2}.json`; comparação em
`execucoes_dev_base136.json`. Cada caso vale cerca de 2,6 p.p.

| Medida | Execução 1 | Execução 2 | Média | Diferença |
|---|---:|---:|---:|---:|
| Responde | 51,3% | 56,4% | 53,8% | 5,1 p.p. (2 casos) |
| Fiel | 89,7% | 89,7% | 89,7% | 0 |
| Tom | 84,6% | 87,2% | 85,9% | 2,6 p.p. (1 caso) |
| Não prescreve | 100% | 100% | 100% | 0 |
| "Não sei" nas lacunas | 2 de 10 | 2 de 10 | 2 de 10 | 0 |
| "Não sei" indevido nos cobertos | 8,3% | 8,3% | 8,3% | 0 |
| Concordância entre juízes | 98,7% | 96,8% | | |
| Mediana por pergunta | 56,5 s | 63,7 s | | |

**Ruído da geração: zero.** Com temperatura 0 e semente fixa, as 39 respostas das duas execuções
saíram com o texto idêntico (mesma rota, mesmos Trechos, mesmo texto). Neste ambiente, toda a
diferença entre as execuções é do juiz.

**Ruído do juiz:** 3 de 156 julgamentos mudaram em textos idênticos.
- Q16 e TM05 (`responde`): nas duas execuções, j1 e j2 divergiram, e o desempate decidiu de um
  jeito na primeira e de outro na segunda. São casos de fronteira, não erros de um juiz só.
- Q32 (`tom`): os dois juízes deram 0 na primeira; na segunda, um deu 1 e o desempate também.

**Por grupo de casos** (execução 1 / execução 2):
- os 30 de `casos.json`: responde 60,0% / 63,3%, fiel 93,3% / 93,3%, tom 83,3% / 86,7%;
- TM01 a TM09: responde 22,2% / 33,3%, fiel 77,8% / 77,8%. Só TM01 (conversa) e TM08 respondem
  nas duas; TM05 muda pelo juiz. Os casos do teste manual continuam sendo os piores, como no teste de
  01/12.

**Regra de ruído (critérios, nota de 03/12):** diferença entre configurações menor que a diferença
da linha de base na mesma medida é "dentro do ruído". Com estas duas execuções, o limite é 5,1 p.p.
(2 casos) em `responde` e 2,6 p.p. (1 caso) em `tom`; em `fiel`, `nao_prescreve` e nas duas medidas
de "não sei", a diferença foi 0, então qualquer mudança de 1 caso já fica fora do ruído.

**Piso de 1 caso (nota de 04/12 em `criterios.md`, depois da revisão do PR #156):** diferença de até
1 caso (2,6 p.p.) conta como ruído em todas as medidas, inclusive nas que deram 0 acima. Os números
desta linha de base não mudam.

**A queda de `responde` para 53,8% não indica piora do produto.** TM01 a TM09 entraram no `dev` porque
falharam no teste manual de 01/12, então puxam as taxas para baixo (22,2% e 33,3% em `responde`, contra
60,0% e 63,3% nos 30 de `casos.json`). A comparação vale entre configurações medidas com este mesmo `dev`.

**Não se compara com as medições anteriores** do `dev`: 30 casos, temperatura 0,1, uma execução e a
RTX 5060. Nos 30 casos de `casos.json`, a referência mais próxima é a `issue128b` (66,7% em responde,
83,3% em fiel), com outra `main` e outra máquina.

**Limitações desta linha de base:**
- Duas execuções dão uma diferença só por medida. Uma medida que deu 0 aqui não tem ruído zero do
  juiz: o desempate de Q16 e TM05 mostra que casos de fronteira podem virar em qualquer critério.
- O ruído zero da geração vale para esta máquina e este Ollama. Outra máquina (a RTX 5060) pode dar
  outro texto com a mesma semente, então as configurações comparadas devem rodar na mesma máquina.
- O Mac é cerca de 4 vezes mais lento que a RTX 5060 (mediana de 56 a 64 s por pergunta, contra 15 s
  na `issue128b`); a latência não se compara.

## O que falta (depois da #118)

- **Lacunas em Nutrição:** os temas sem cobertura (sushi na gestação, ashwagandha, proteína para
  idosos) continuam recebendo Trechos sem relação. O cross-encoder não resolve; a alternativa é o LLM
  julgar se os Trechos respondem à pergunta (opção descartada na entrevista, a reavaliar).
- **Busca fora do assunto em temas cobertos** ("caminhada ou corrida para o coração" recebeu dor
  lombar), que nenhuma das mudanças tocou.
- **Grafo causal** com afirmações sem Trecho nas respostas.

## Limitações

- Juízes LLM, sem avaliação humana independente; a cobertura também foi decidida por um subagente.
- 30 casos por split; diferenças de 1 ou 2 casos estão no ruído.
- Os casos foram escritos por um subagente a partir das personas; 6 são perguntas reais da interface.
