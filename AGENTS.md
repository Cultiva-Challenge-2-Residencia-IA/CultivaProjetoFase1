# Orientações para trabalhar no CULTIVA

> **Mantenha este arquivo e o `CLAUDE.md` atualizados.** Eles são a referência de agentes e pessoas sobre o estado do projeto. Quem muda comportamento, arquitetura, comandos, fluxo de trabalho ou uma decisão da equipe atualiza os dois **no mesmo PR**. Antes de concluir uma tarefa, confira se algo que eles afirmam ficou desatualizado (issues citadas, números, módulos, flags, decisões) e corrija. Informação velha aqui é pior do que nenhuma, porque leva a decisões erradas.

- Leia `README.md`, `CONTRIBUTING.md`, `corpus/README.md` e `corpus/manifest.yaml` antes de alterar o projeto. O `docs/contexto-projeto.md` (03/11/2026) tem o histórico, mas está desatualizado em relação ao corpus e ao código (veja "Inconsistência conhecida" no `CLAUDE.md`). Consulte os documentos originais vinculados no contexto para regras e requisitos; informe limitações de acesso sem presumir conteúdo.
- Inspecione `git status` e os arquivos envolvidos. Preserve alterações locais e limite o diff ao pedido; não reverta, mova nem sobrescreva trabalho existente sem necessidade autorizada.
- O CULTIVA é um projeto da Residência em Inteligência Artificial para jovens adultos e estudantes (18+), com Nutrição, Saúde Física e Estudos. A IA oferece apoio educativo e organizacional, sem diagnóstico, prescrição ou substituição de profissionais.
- Parte da árvore ainda é esqueleto: diretórios só com `.gitkeep` (como `src/agents/estudos/`, `src/agents/fisica/` e `src/broker/`) não são funcionalidades implementadas. O que existe de fato (pipeline de corpus, RAG de Nutrição, testes e CI) está descrito no `CLAUDE.md` e no `README.md`; não invente stack, comandos nem testes além deles.
- A arquitetura do repositório `Documentacao-Cultiva` é uma **proposta provisória, ainda não validada**. Diferencie requisitos, propostas, pendências e implementação observada.

## Análise crítica e evidências

- Classifique cada afirmação: **requisito aprovado** somente com referência explícita à decisão de aprovação; **requisito documentado, aprovação não confirmada** quando faltar essa evidência; **proposta técnica** para uma solução candidata; **hipótese** para benefício ou comportamento ainda a testar. Prioridade no MVP, presença na documentação e implementação não comprovam aprovação ou eficácia.
- Avalie criticamente a solução existente, inclusive decisões anteriores e estas orientações. Para inconsistências e alternativas, apresente evidência verificável (arquivo/trecho, documento ou resultado), separe observação de inferência e explique impactos, limitações e como comparar as opções.
- Não presuma que a arquitetura mais complexa é melhor. Compare propostas com alternativas mais simples sob os mesmos critérios e explicite os custos e benefícios ainda desconhecidos.
- As avaliações devem poder revelar falhas e resultados desfavoráveis ao projeto. Defina critérios antes da comparação, preserve resultados negativos, registre método, versões, casos e limitações; não selecione apenas exemplos favoráveis nem ajuste métricas para encobrir falhas. Admita revisão de decisões, simplificação ou abandono de uma proposta quando a evidência justificar.
- Ausência de implementação ou de testes significa falta de evidência de execução; não a apresente como sucesso nem como falha medida. Aprovação não confirmada também não significa rejeição.

## Etapa atual: sistema multiagentes (Nutrição e Saúde Física)

- Situação de cada frente (corpus, risco, multiagentes, relevância, multimodal, coletor, lacunas), com números e decisões: [`docs/agentes/estado-do-codigo.md`](docs/agentes/estado-do-codigo.md).
- A orquestração é um grafo LangGraph (`src/orquestrador/`, issue #76). Portões de segurança ficam no grafo principal, antes de qualquer agente, nunca dentro de um subgrafo. Cada agente é um subgrafo que lê `pergunta` e `top_k` e escreve `resposta`. Mudança no grafo que não pretende mudar respostas deve deixar os relatórios do benchmark v1 e do v2 idênticos. As observações do Langfuse ficam dentro de cada nó, e a raiz fica em `consult()`, fora do grafo: não use o callback do LangGraph, que registraria a pergunta antes do portão de risco.
- O portão de risco existe só para texto. A camada LLM (`src/guardrails/risco/classificador_llm.py`) roda só no Ollama local, nunca na Groq (ADR 0003), é consultada no portão de risco do grafo quando o léxico não aciona e qualquer falha dela faz valer só o léxico; sem Ollama (CI, benchmark, testes) ela fica desligada. Mudanças no léxico ou na mensagem de acolhimento precisam ser revisadas no PR e medidas nos dois conjuntos de `eval/risco/`. O léxico e o holdout mudam em PRs de pessoas diferentes (`eval/risco/README.md`). Não amplie o léxico a partir do holdout.
- Layout do corpus: originais em `corpus/nutricao/originais/<nome>.pdf` (layout plano, com a versão no manifesto e no nome do arquivo), Markdown convertido em `corpus/nutricao/markdown/` e Trechos em `corpus/nutricao/rag/`. Preserve os originais e a correspondência por identificador e versão (`corpus/README.md`). Cada Trecho traz o campo `area` (`nutricao` ou `saude_fisica`, do manifesto), que vai para o cabeçalho contextual (ADR 0002, adendo de 26/11/2026, issue #120).
- Mantenha `corpus/manifest.yaml` como catálogo único das fontes, com a estrutura existente `version` e `sources`. Reutilize `id`, `source`, `license` e `version`; registre também `approval_status` e os caminhos dos arquivos conforme o contexto. Não crie um catálogo paralelo `sources.yaml`.
- Toda fonte precisa manter origem verificável, licença, versão e status de revisão. Metadados ausentes ficam explicitamente pendentes; não suponha licença nem cadastre fontes fictícias.
- A conversão para Markdown não aprova uma fonte. Confira texto, tabelas, unidades e referências contra o original; uso técnico exige revisão concluída e `approval_status: aprovado` (RN04, RN16, RN17, RF-IA01).
- Licenças: a equipe registrou em 06/11/2026 um aceite de risco para o uso acadêmico e sem fins lucrativos (ver `corpus/README.md`). Por isso a licença **não é critério de aprovação** nem bloqueia o uso técnico. Isso não autoriza supor licença: continue registrando a licença real ou `pendente`, e não estenda o aceite a uso comercial, vitrine paga (RN12) ou uso fora deste projeto sem nova decisão.
- Publicação do corpus (decisão de 12/11/2026): o repositório continua **público com os PDFs originais**, os Markdown e os Trechos, dentro do mesmo aceite de risco. Se um titular pedir, o arquivo e os derivados saem do repositório (`corpus/README.md`).
- Separe o corpus científico de dados pessoais: perfis, registros de hábitos/saúde, conversas, fotos, áudios e PDFs enviados por usuários não entram no corpus, no manifesto ou em seus derivados. O núcleo integrado de registros do produto não elimina essa separação.

## Provedor de LLM e dados pessoais (ADR 0003)

- O padrão é **Ollama local** (`LLM_PROVIDER=ollama`, com `OLLAMA_NO_CLOUD=1`). Sem Ollama disponível, o consultor usa a síntese extrativa local, que também é o modo do CI.
- Conversa social (`src/orquestrador/conversa.py`): a chamada de reescrita reconhece cumprimento, "tudo bem?", agradecimento e despedida em qualquer forma e escreve uma resposta curta; ela só é usada se passar na checagem por código (curta, sem número, sem termo de área, sem pedir dado pessoal), e o convite do chat é acrescentado por código. A resposta social não pode trazer conteúdo de saúde (RN01 a RN04). As regras ficam como reserva.
- Se o Ollama estiver disponível e não responder (tempo limite `OLLAMA_TIMEOUT`, 180 s por padrão, erro ou JSON fora do esquema), a síntese extrativa sai com `fundamentacao_status="extrativa_apos_falha_do_llm"` e a falha vai ao log. No chat, se esse texto extrativo estiver em inglês (artigos de Saúde Física), a pessoa recebe um aviso em português, e não o texto copiado; o aviso não cita fontes nem diz que elas tratam da pergunta, porque com a falha não se sabe (issue #132), e encaminha a um profissional.
- A Groq é alternativa desativada por padrão: exige `LLM_PROVIDER=groq` **e** `ALLOW_EXTERNAL_LLM=true`, além da chave. Mesmo assim, só com entradas sintéticas ou desidentificadas, até que retenção, contrato de não treinamento e LGPD sejam verificados.
- A máscara de dados pessoais (`src/guardrails/pii`) é defesa adicional, não anonimização.
- Observabilidade (Langfuse, ADR 0003, item 5): opcional e desligada por padrão. O destino padrão é local (`http://localhost:3000`); servidor externo, inclusive a nuvem do Langfuse, exige `ALLOW_EXTERNAL_LANGFUSE=true` e só recebe perguntas sintéticas ou desidentificadas. Todo texto dos spans é mascarado pelo SDK, e mensagem que o portão de risco detecta não é registrada (só as categorias). O portão é por léxico e deixa passar a maioria das frases de risco novas (#48): não afirme que o Langfuse não guarda mensagens de risco. Não envie o split `test` ao dataset do Langfuse sem `--incluir-test`. Os scores de cada trace (`scores_da_resposta` em `src/observabilidade.py`) são indicadores 0/1, para que a média no painel seja a taxa; ao criar um caminho de resposta novo, inclua-o em `tipo_de_resposta`. A lacuna do filtro de relevância (#105) entra como `lacuna_de_relevancia` (pelo `fundamentacao_status`) e conta em `nao_sei`; o nó `filtro_relevancia` grava também o score `lacuna_relevancia`.
- O modo "LLM puro" (resposta sem Trechos e sem checagem de citações) existe só para a ablação e precisa ser ligado pela configuração; busca vazia no produto cai na extrativa ou no "não sei".
- Embeddings (ADR 0006, proposta técnica): **`EMBEDDING_MODEL_NAME=intfloat/multilingual-e5-large`**, local pelo fastembed (nada sai da máquina, RNF05), com os prefixos `query: ` e `passage: `. Venceu o MiniLM-L12 (anterior) e o mpnet na comparação da #15 (`eval/runs/comparacao_embeddings_issue15.md`; MRR do v2 `dev` 0,815 contra 0,732). O limiar do "não sei" (`ABSTENCAO_LIMIAR_COSSENO=0.845`) depende do modelo: ao trocar o modelo, recalibre com `src/evaluation/comparacao_embeddings.py`, só no `dev`. A folga do limiar é pequena (0,001 no conjunto atual). Os vetores ficam num cache por modelo e texto (`EMBEDDING_CACHE_PATH`); sem ele, indexar leva cerca de 19 minutos. Não ponha o modelo real no caminho do pytest: os testes usam o modelo de hashing `cultiva/hash-teste` (`tests/conftest.py`), e só os marcados com `embeddings_reais` usam o e5-large, no job de avaliação do CI, com os vetores pré-calculados (`src/retrieval/precalcular_vetores.py`) que o CI da `main` salva e os PRs restauram. Não aumente `EMBEDDING_LOTE_MODELO` (16): lotes grandes do e5-large estouram a memória do runner do CI.
- Modelo local (ADR 0004, proposta técnica): **`OLLAMA_MODEL=gemma4:e4b`** e reserva **`OLLAMA_FALLBACK_MODEL=qwen2.5:7b`**. O gemma venceu a comparação da #55 em fidelidade (94% contra 68% a 71%, prompt anterior à #12; `eval/modelo_local/`, guia em `resultados_explicados.md`). A reserva saiu da regra do 2º colocado (`qwen3.5:9b`) porque, com o prompt atual, o `qwen2.5:7b` empatou em fidelidade e foi melhor em conformidade de citação, latência e VRAM (`eval/modelo_local/fundamentacao_prompt_atual/`). As chamadas usam `think: false`, `num_ctx` 8192 e `num_predict` 2048; com 1024 o gemma trunca o JSON da citação por frase. Não mude essas opções sem medir de novo. Conformidade de citação confere a forma e, com o prompt v4 (#67), que a citação existe literalmente no Trecho, mas não que a frase se limite a ela (exagero): não afirme ganho de fidelidade sem nova amostra julgada (a do `gemma4:e4b` com o prompt v4 teve 83%, por juiz automático). Prescrição é medida, mas não elimina modelo: essa garantia fica com o guardrail de saída (#39).

## Avaliação

- Ao revisar um PR, aplique o [`CODING_STANDARDS.md`](CODING_STANDARDS.md).
- Régua (`eval/regua/`): `responder` grava o commit e confere se o gemma está na GPU; `exportar` gera o lote com nome neutro para os juízes, que seguem `eval/regua/prompt_juiz.md`; `importar` traz os julgamentos e monta o desempate. Para comparar configurações de busca no v2, use `benchmark_v2 --estrito`.

- **Ajuste só no `dev`.** O split `test` dos conjuntos (`eval/golden/v2/`, `eval/golden/saude_fisica/`, `eval/golden/resposta/`, `eval/abstencao/`) e os holdouts (`eval/risco/holdout.json`) medem; não orientam mudanças. Um holdout que orientou regras vai para o `dev`, e o próximo é escrito por outra pessoa, sem olhar as regras.
- Os holdouts têm o SHA-256 registrado em `eval/holdouts.sha256.json` (`tests/test_holdouts.py`). Atualizar o registro é uma decisão explícita, justificada no PR; não o atualize para fazer um teste passar.
- O golden set de Saúde Física (issue #98) em `eval/golden/saude_fisica/{dev,test}.json` (72 casos: 36 `dev`, 36 `test`, esquema próprio estendendo o v2, todos revisados manualmente em `status_revisao: revisado`) é informativo e não integra gate de CI; validação, estatísticas e avaliação via `uv run python -m src.evaluation.golden_saude_fisica validar|estatisticas|avaliar [--incluir-test]`. Em `eval/abstencao/casos.json`, o caso `ABS-FNU-09` foi atualizado para pergunta fora de Nutrição e Saúde Física após a inclusão das fontes de dor lombar no corpus.
- Números medidos só no que orientou a solução indicam cobertura, não generalização; diga isso quando apresentá-los.
- Gate com falha conhecida (`falha_conhecida` em `eval/gates.toml`) continua sendo falha: ele só deixa de pintar o job de vermelho. Remova a marcação quando a issue citada resolver.
- Régua de perguntas reais (issue #118, `eval/regua/`): mede o chat inteiro com 60 perguntas como as pessoas escrevem (30 `dev`, 30 `test`), dois juízes às cegas e rubrica 0/1. Mudança que afeta as respostas deve ser medida no `dev` da régua; o `test` só é rodado no fim de um ciclo, uma vez. Não ajuste prompt, limiar ou vocabulário a partir do `test`.
- Contexto oráculo (issue #131, `eval/oraculo/`): no `dev` da régua, troca a busca pelos Trechos de um gabarito às cegas para separar erro de busca de erro de geração. Resultado de 01/12/2026: 4 erros de busca e 2 de geração (os 2 com Trechos do gabarito descartados pelo filtro de relevância de Saúde Física), então a busca com a subpergunta (#138) vem antes do prompt v6 (#134).

## Verificação

- Em alterações documentais, confira links, caminhos, consistência com as fontes e o diff completo, incluindo arquivos novos; execute `git diff --check`.
- Ao alterar código, rode `uv run ruff check .` e `uv run pytest -q`. Ao alterar o corpus, rode `corpus/scripts/verify_corpus.py`. Quando a mudança puder afetar a recuperação ou as respostas, rode o benchmark v1 duas vezes (os relatórios precisam ser idênticos), o benchmark v2 e o `gate.py` (comandos no `CLAUDE.md`), e registre as métricas, inclusive as que pioraram.
- Abra issues e PRs com os modelos de `.github/` e siga o fluxo do `CONTRIBUTING.md` (Conventional Commits em português, `Closes #N` ou `Refs #N`, revisão por outra pessoa).
- Ao concluir, confira se `AGENTS.md` e `CLAUDE.md` continuam corretos e atualize-os no mesmo PR quando a mudança os afetar.
- Ao concluir, informe arquivos alterados, verificações realizadas e pendências; mantenha decisões em aberto identificadas como tal.

## Agent skills

Configuração lida pelas skills de engenharia (mattpocock/skills) de quem as usa. Não muda o fluxo de quem não usa.

### Issue tracker

Issues e specs no GitHub Issues deste repositório, com os modelos de `.github/ISSUE_TEMPLATE/`. Ver `docs/agents/issue-tracker.md`.

### Triage labels

Sem rótulos de triagem: use os rótulos que o repositório já tem. Ver `docs/agents/issue-tracker.md`.

### Domain docs

Contexto único: `GLOSSARY.md` na raiz e ADRs em `docs/adrs/`. Ver `docs/agents/domain.md`.
