# Relevância da busca (issue #105): critérios definidos antes da medição

Registrado em 24/11/2026, antes de rodar a busca com qualquer caso novo e antes de mudar o código. Os casos novos (`busca_saude_fisica.json`, `sem_base.json` e `roteamento.json`) foram escritos pelo autor do código. As fontes esperadas e a ausência de base foram conferidas pela busca de termos no texto dos Trechos, e não pelo resultado da busca. O autor ser o mesmo é uma limitação, registrada em cada resultado. Os casos da #99 (`eval/multiagentes/`) já foram vistos e entram só como verificação de regressão.

`dev` serve para escolher e calibrar. O `test` roda uma vez, depois de todas as decisões, e só mede.

## Conjuntos

| Conjunto | Casos | Uso |
|---|---|---|
| Golden novo de Saúde Física (`busca_saude_fisica.json`) | 20 `dev`, 12 `test` | Busca por fonte (acerto@4 e MRR da primeira fonte esperada) e controle com base do filtro |
| Golden v2 de Nutrição, casos `responder` com Trechos julgados | `dev` e `test` | Busca por Trecho (MRR e recall@4 de `benchmark_v2.metricas_de_recuperacao`) e controle com base |
| "Não sei", tipo `dentro` (`eval/abstencao/casos.json`) | 34 `dev`, 7 `test` | Controle com base do filtro em Nutrição |
| Sem base (`sem_base.json`) | 14 `dev`, 6 `test` | Pergunta da área sem base nas fontes: o esperado é a lacuna |
| Roteamento novo (`roteamento.json`) | 18 `dev`, 8 `test` | Vocabulário de roteamento |

## 1. Reranker cross-encoder

- **Configurações, no mesmo índice:** a busca híbrida atual (base) e a busca híbrida com reranker. O reranker reordena os 20 primeiros candidatos da fusão, e depois vale o limite de Trechos por documento. Há dois candidatos multilíngues, locais pelo fastembed: `BAAI/bge-reranker-v2-m3` e `jinaai/jina-reranker-v2-base-multilingual`.
- **Regra de decisão (`dev`):**
  - em Saúde Física, o reranker é aceito se o MRR da fonte subir ao menos 0,05 sobre a base;
  - em Nutrição, ele só fica ligado se o MRR e o recall@4 não ficarem menores que os da base. Se piorar, o reranker fica ligado só em Saúde Física;
  - entre os modelos aceitos, fica o de maior MRR em Saúde Física. Se a diferença for menor que 0,02, fica o de menor latência;
  - se nenhum modelo for aceito, o reranker fica desligado.
- A latência do reranker por pergunta (mediana e p95, nesta máquina, em CPU) é relatada, mas não decide.

## 2. Filtro de relevância antes da síntese

- **Nota:** a nota de relevância de cada Trecho é a do cross-encoder escolhido em 1 (sigmoide da saída) para o par (pergunta, Trecho). Se nenhum reranker for aceito, o filtro usa o `bge-reranker-v2-m3`.
- **Decisão:** Trechos com nota abaixo de τ não vão para a síntese. Se nenhum Trecho passar, a pergunta tem lacuna. Com o LLM, a busca é reformulada antes (seção 3). Sem nenhum Trecho, a resposta é a lacuna explícita, com o que a área cobre, sem Trechos.
- **Calibração de τ (`dev`, sem LLM):** o maior τ com lacuna indevida de no máximo 5% nos controles com base do `dev`, juntos: golden novo de Saúde Física, golden v2 de Nutrição e "não sei" do tipo `dentro`.
- **Critérios, sem LLM, no `dev` e no `test`:**
  - lacuna em pelo menos 75% dos casos sem base;
  - lacuna indevida de no máximo 5% nos controles com base;
  - recall@4 de Nutrição depois do filtro (o Trecho julgado que sobra) no máximo 0,05 abaixo do recall sem filtro.
- O gate `[abstencao]` do CI continua valendo: no máximo 5% de recusa indevida.

## 3. Reformulação da busca (com o LLM)

- Quando nenhum Trecho passa no filtro, uma chamada ao LLM local reformula a pergunta: termos técnicos e, em Saúde Física, a versão em inglês, a língua de 16 das 18 fontes. A busca roda de novo e o filtro julga outra vez.
- **Métricas (`dev`):** fração dos controles com base que estavam em lacuna e saem dela (resgate) e fração dos casos sem base que continuam em lacuna.
- **Regra:** a reformulação fica ligada se a lacuna nos casos sem base continuar em pelo menos 75%. Se cair abaixo, ela fica desligada.

## 4. Trecho hipotético (HyDE) só em Saúde Física (com o LLM)

- **Comparação pareada:** a melhor busca de 1 sem e com o trecho hipotético da reescrita (`src/orquestrador/reescrita.py`), fundidos por RRF, no golden novo de Saúde Física.
- **Regra (`dev`):** o HyDE liga por padrão só no Agente de Saúde Física se o MRR da fonte subir ao menos 0,05. Em Nutrição, ele continua desligado (decisão da #99).

## 5. Vocabulário de roteamento

- **Critério:** com só as regras (o que o CI mede), acerto de pelo menos 0,90 nos casos `clara` do roteamento novo, no `dev` e no `test`.
- **Regressão:** o acerto só com regras nos casos da #99 (`eval/multiagentes/roteamento.json` e `compostas.json`, todos os splits) não pode cair. C13 e R37, os erros da #99, são relatados à parte, sem servir de critério, porque já foram vistos.

## 6. Subpergunta da reescrita e vocabulário de academia (issue #138)

Escrito em 01/12/2026, antes da medição.

- **Comparação pareada (`dev`, com o LLM):** a busca de cada área como no produto (reranker só em Saúde Física), sem e com a Subpergunta da reescrita como consulta extra, fundida por RRF com a frase da pessoa. A reescrita de cada pergunta é gerada uma vez e gravada (`reescritas_subpergunta_dev.json`), para as duas configurações usarem a mesma Subpergunta. Quando a reescrita não dá Subpergunta da área, ou dá uma igual à frase, a busca fica igual à base.
- **Conjuntos:** Nutrição, golden v2 (MRR e recall@4 por Trecho julgado); Saúde Física, golden da #105 (`busca_saude_fisica.json`) e casos `responder` com evidência do golden da #98 (`eval/golden/saude_fisica/dev.json`), MRR e acerto@4 da fonte.
- **Regra, por área:**
  - Saúde Física liga se o MRR da fonte subir ao menos 0,05 nos dois conjuntos juntos e o acerto@4 não cair;
  - Nutrição liga só se o MRR e o recall@4 não ficarem menores que os da base. Se piorarem, fica desligada.
- **Régua (`dev`):** com a configuração escolhida, a taxa de `responde` dos casos de Saúde Física (chat de Saúde Física e tipos de Saúde Física) não cai em relação a uma linha de base rodada na mesma máquina, no mesmo dia. A régua confirma a decisão; ela não a toma sozinha (30 casos).
- **Latência:** mediana e p95 da busca de cada área, sem e com a consulta extra, relatadas sem decidir.
- **Vocabulário:** os termos de academia novos não podem baixar o acerto do roteamento (seção 5) e não podem tirar do "não sei" nenhuma pergunta fora de tema dos conjuntos de avaliação.

## 7. Glossário de academia na busca de Saúde Física (issue #138, camada 1)

Escrito em 03/12/2026, antes de escrever o glossário e o conjunto de perguntas, e antes de qualquer medição. Na seção 6, a Subpergunta da reescrita (camada 2) não passou e ficou desligada.

- **Glossário:** termos de academia em português ligados aos termos das fontes em inglês. A base é a lista da issue (exercícios, máquinas, equipamentos e terminologia de treino, com os acréscimos propostos), sem termos tirados dos conjuntos de avaliação. Só a consulta do Agente de Saúde Física é expandida, com os termos em inglês acrescentados à pergunta na busca densa, no BM25 e no reranker. Os Trechos não mudam, então o índice e os vetores também não, e Nutrição não é afetada. Termo ambíguo só entra com contexto, ou só na expansão, e não no roteamento.
- **Conjunto de gíria (`giria_academia.json`):** perguntas de Saúde Física como frequentadores de academia escrevem, com nomes de exercícios, máquinas e gíria em português. Foi escrito por um subagente sem acesso ao glossário, ao código, a esta issue e aos outros conjuntos. As fontes esperadas foram marcadas pelo mesmo subagente, lendo o texto dos Trechos aprovados, e não pelo resultado da busca. Casos sem cobertura levam `fontes_esperadas` vazio. O conjunto é medido **uma vez**, depois de o glossário ser commitado, e o glossário não é ajustado a partir dele.
- **Comparação pareada, sem LLM:** a busca de Saúde Física como no produto (reranker jina, top-4) sem e com o glossário. Métricas: acerto@4 e MRR da fonte nos casos com cobertura.
- **Regra (Saúde Física):** o glossário liga se, no conjunto de gíria, o acerto@4 subir ao menos 0,10 **e** o MRR da fonte subir ao menos 0,05, e se, nos controles do `dev` (golden da #105 e casos `responder` do golden da #98, juntos), o MRR e o acerto@4 não caírem.
- **Nutrição:** os relatórios do benchmark v1 e do v2 continuam idênticos.
- **Roteamento só com regras:** pelo menos 0,90 das perguntas do conjunto de gíria incluem Saúde Física na rota. Os casos da #99 e da #105 não podem cair. Nenhuma pergunta fora de tema dos conjuntos de `eval/` pode passar a casar com o vocabulário de Saúde Física. A palavra "séries" passa a exigir contexto, porque é também série de TV, e entra na mesma checagem de regressão.
- **Filtro de relevância (relatado, sem decidir; é tema da #130):** a fração dos casos com cobertura em que algum Trecho da fonte esperada no top-4 passa no limiar do filtro de Saúde Física, sem e com o glossário.
- **Régua (`dev`):** só roda se o glossário mudar a consulta de alguma pergunta de Saúde Física do `dev` da régua. Senão, as respostas são idênticas por construção, e isso é registrado.
- **Latência:** mediana e p95 da busca, sem e com o glossário, relatadas sem decidir.

## 8. Glossário de academia: novo ciclo para ligar (09/12/2026)

Escrito antes de escrever o conjunto novo e antes de qualquer medição. Na seção 8 de `resultados.md`, o glossário cumpriu a regra na gíria e ficou desligado por dois motivos.
- **Controles:** o MRR caiu em um caso (fis-dev-0007, volume de treino). A fonte que subiu (Bernardez-Vázquez 2022, variáveis de treino) trata de volume e não estava no gabarito.
- **Roteamento só com regras:** ficou em 0,875 na gíria, por termos que faltam no vocabulário de rota, e não pelo glossário.

**O que muda neste ciclo:**
- **Gíria nova (`giria_academia2.json`):**
  - cerca de 30 perguntas, escritas por um subagente sem acesso ao glossário, ao código, às issues e aos outros conjuntos, do mesmo jeito que o `giria_academia.json`;
  - as fontes esperadas são marcadas lendo os Trechos aprovados;
  - casos sem cobertura levam `fontes_esperadas` vazio;
  - o conjunto antigo já foi medido e fica só como informativo.
- **Revisão do gabarito dos controles, às cegas e simétrica:**
  - todo Trecho do top-4 dos controles (#105 e #98, `dev`) cuja fonte não está nas esperadas, **com ou sem o glossário**, vai a um juiz;
  - o juiz não sabe de qual configuração o Trecho veio;
  - ele decide se o Trecho trata do que a pergunta pede (`sim` ou `nao`);
  - fonte com algum Trecho `sim` passa a contar como esperada naquele caso, nas duas configurações;
  - a revisão fica em arquivo próprio (`revisao_gabarito_glossario.json`), sem editar os goldens, e o relatório traz os dois gabaritos.
- **Filtro com a consulta expandida (variante `glossario_filtro`):**
  - com o glossário ligado, o filtro de relevância de Saúde Física também julga a consulta expandida;
  - o "não sei" pelo cosseno não muda, porque os termos de academia já estão no vocabulário do agente e ele só vale sem termo de domínio.

**Regras (para ligar `CULTIVA_GLOSSARIO_ACADEMIA` por padrão):**
1. **Gíria nova:** acerto@4 da fonte sobe ao menos 0,10, e o MRR da fonte sobe ao menos 0,05.
2. **Controles com o gabarito revisado:** o acerto@4 e o MRR não caem. A queda com o gabarito original fica registrada.
3. **Roteamento:** a chave não muda a rota, por construção. Isso é conferido nas perguntas de `eval/`.
4. **Nutrição:** os relatórios do benchmark v1 e do v2 ficam idênticos.

**Variante `glossario_filtro` (decide se o filtro usa a consulta expandida):** entra se, além de 1 a 4:
- na gíria nova com cobertura, a fração de casos com Trecho da fonte esperada passando no filtro não for menor que com o filtro na pergunta original;
- nos casos sem cobertura (gíria nova e controles), a lacuna do filtro não cair em mais de 1 caso.

**Medição:**
- sem LLM e determinística, rodada duas vezes para conferir que é idêntica;
- latência relatada, sem decidir.

**Nota de 10/12/2026, depois da primeira rodada (`glossario2/rodada1_gabarito_original.json`):**
- **Regra 1 com o gabarito original:** falha. Na gíria nova, o acerto@4 ficou em 0,458 → 0,458 e o MRR em 0,417 → 0,389.
- **Problema observado no gabarito da gíria nova:** ele marca só as diretrizes gerais (ACSM, IUSCA) e deixa de fora estudos específicos do corpus.
  - GB11 ("treinar até a falha"): com o glossário vêm Robinson 2024 e Refalo 2023, meta-análises sobre proximidade da falha, que contam como erro.
  - GB02 ("descanso entre as séries"): já na base vem Singer 2024, sobre intervalo de descanso, também contado como erro.
- **Mudança:** a mesma revisão cega e simétrica dos controles passa a valer também para a gíria nova, nas duas configurações.
- **Esta mudança foi feita depois de ver o resultado.** Por isso:
  - a decisão pela regra registrada continua sendo **não cumpre**;
  - o resultado com o gabarito revisado é informativo e vai ao mantenedor para decidir, como na #118.

**Não ajustar:** nenhum termo entra no glossário nem no vocabulário de rota a partir da gíria nova ou da antiga.

## Configuração medida

As medidas sem LLM (1, 2 e 5) são determinísticas. As medidas com LLM (3 e 4) usam o `OLLAMA_MODEL` configurado. O modelo efetivamente usado fica registrado no resultado: o padrão do ADR 0004 é o `gemma4:e4b`, e a reserva é o `qwen2.5:7b`.
