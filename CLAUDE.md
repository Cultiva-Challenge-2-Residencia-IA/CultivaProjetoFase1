# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Regras do projeto

> **Mantenha este arquivo, o `AGENTS.md` e o [`docs/agentes/estado-do-codigo.md`](docs/agentes/estado-do-codigo.md) atualizados.** Ao mudar comportamento, arquitetura, comandos, fluxo de trabalho ou uma decisão da equipe, atualize-os no mesmo PR (o detalhe e os números vão para o `estado-do-codigo.md`; aqui ficam só regras, mapa e comandos); antes de concluir uma tarefa, confira se algo que eles afirmam ficou desatualizado (issues, números, módulos, flags, decisões) e corrija.

As regras de trabalho estão em [AGENTS.md](AGENTS.md) e valem integralmente aqui. Leia-o junto com [CONTRIBUTING.md](CONTRIBUTING.md) (fluxo de issue, branch, commit, PR e revisão) e [corpus/README.md](corpus/README.md) antes de alterar o repositório. Em resumo:

- O CULTIVA é um app de apoio educativo/organizacional (18+) em Nutrição, Saúde Física e Estudos. A IA **não** diagnostica nem prescreve.
- Requisitos (RN, RF-A, RF-IA, RNF) e a arquitetura vêm do repositório [Documentacao-Cultiva](https://github.com/Cultiva-Challenge-2-Residencia-IA/Documentacao-Cultiva). A arquitetura é uma **proposta provisória, ainda não validada**. Classifique as afirmações em: requisito aprovado / documentado, aprovação não confirmada / proposta técnica / hipótese.
- Etapa funcional atual: **sistema multiagentes** (issue #99, ADR 0005): Agente de Nutrição (corpus e RAG da semana 2, PRs #30 a #33), **Agente de Saúde Física** (29 fontes aprovadas em `corpus/saudefisica/rag`: as 18 de 24/11/2026 e 11 artigos de treino de força e recuperação aprovados pelo mantenedor em 26/11/2026, issue #115) e **Agente de Estudos** (issue #58: `src/agents/estudos/`, `POST /chat/estudos`, 4 fontes aprovadas pelo mantenedor em 08/12/2026 em `corpus/estudos/rag/` somando 673 Trechos, com guardrail de integridade acadêmica como proposta técnica pendente de aprovação), com Chat geral (Orquestrador e Sincronizador) e Chats de área com Histórico. Vocabulário em `GLOSSARY.md` (inclui Contexto do App e perfil da #179, Resumo semanal da #181 em `POST /resumo/semanal` e Ação proposta ainda pendente, do adendo de 06/12/2026 ao ADR 0005, issue #178). Deploy (issue #160): API em container numa VPS, LLM no Ollama de um computador com GPU pela tailnet, só `/chat` exposto pelo Tailscale Funnel; passo a passo em `infra/README.md`. O portão de risco (issue #9) existe só para texto; o léxico e a mensagem de acolhimento foram revisados pela equipe, sem profissional de saúde.
- Escreva em português do Brasil, como o restante do repositório.
- Branches (issue #165): o trabalho entra na `develop`, a branch padrão; branch nova sai dela e o PR aponta para ela. A `main` é a produção: cada push nela atualiza a API na VPS (`.github/workflows/deploy.yml`), e ela só recebe PR da `develop` quando a equipe decide publicar.

## Mapa do código

Detalhe de cada módulo, decisões e números: [`docs/agentes/estado-do-codigo.md`](docs/agentes/estado-do-codigo.md). Leia a seção do módulo antes de mudá-lo; os números de cada avaliação ficam no `resultados.md` da pasta `eval/` dela.

- `corpus/`: manifesto, originais, Markdown, Trechos e scripts (`corpus/scripts/`, ambiente próprio em `corpus/.venv`); coletor de fontes (`coletar_fonte.py`, issue #106). Regras em `corpus/README.md` e na seção abaixo.
- `src/rag/`: contrato do Trecho (ADR 0002), carga com o gate de aprovação, "não sei" (`abstencao.py`), filtro de relevância (`relevancia.py`) e checagem de citações (`verificador/citacoes.py`).
- `src/retrieval/`: busca híbrida (BM25 + ChromaDB com e5-large, RRF, 2 Trechos por documento), cache de vetores, reranker cross-encoder, TACO e grafo causal; a busca de Saúde Física (glossário, consulta em inglês, HyDE e o que o filtro julga) é montada num lugar só, `busca_saude_fisica.py` (issue #228).
- `src/orquestrador/`: grafo principal (portões antes de qualquer agente), reescrita, roteamento, conversa social, redator, Fatos do Usuário, resumo semanal (`resumo_semanal.py`) e Sincronizador.
- `src/agent/`, `src/agents/`: Agente de Nutrição (subgrafo em `src/agents/nutricao/grafo.py`), Agente de Saúde Física (`src/agents/fisica/`), Agente de Estudos (`src/agents/estudos/`), cliente do LLM (Ollama local, ADR 0004) e guardrails legais (Lei 8.234 e 9.696).
- `src/guardrails/`: risco (léxico e camada LLM local), sinal de alerta (léxico e camada LLM ligada por padrão via `CULTIVA_ALERTA_LLM`), prompt injection e máscara de dados pessoais.
- `src/chat/`: serviço dos chats, Histórico, autenticação, Fatos do Usuário e lacunas; `src/api.py` expõe os endpoints.
- `src/multimodal/`: PDF, foto e áudio enviados pelo usuário, só em memória (RNF26); o áudio é transcrito localmente (`audio.py`, issue #155).
- `src/operacao/`: operação em produção, só com a biblioteca padrão e o `httpx` (não importa o resto do produto): vigia da VPS, alertas por limite, drift semanal, leitura das métricas do Langfuse, envio pelo Telegram e log de acesso em JSON. Limites em `eval/operacao.toml`.
- `src/evaluation/` e `eval/`: benchmarks, régua de perguntas reais, golden sets e resultados; `eval/holdouts.sha256.json` protege os `test`.
- `src/observabilidade.py`: Langfuse opcional (ADR 0003); o Contexto do App é ocultado do início ao fim de cada pedido (inclusive valores curtos e a forma com a máscara de dados pessoais), sem armazenamento global. O span raiz `chat` abre antes dos portões; a falha do Ollama coberta pelo modelo externo e o 503 saem como WARNING (issue #207).
- ADRs em `docs/adrs/`; vocabulário em `GLOSSARY.md`; padrões de revisão em `CODING_STANDARDS.md`.

## Comandos (na raiz do repositório)

Aplicação:

```bash
uv sync
uv run ruff check .
uv run pytest -q                                   # modelo de embeddings de teste, cerca de 30 s
CULTIVA_TESTES_EMBEDDINGS_REAIS=true uv run pytest -m embeddings_reais -q   # e5-large real

# Pré-calcular o cache de vetores (aprovadas de Nutrição e Estudos; --todas inclui pendentes e Saúde Física)
uv run python -m src.retrieval.precalcular_vetores [--todas]

# Benchmark offline, determinístico, sem LLM (regrava data/benchmark/baseline_report.json)
uv run python -m src.evaluation.run_benchmark --no-ollama

# Benchmark v2 (Trecho e página esperados; regrava data/benchmark/benchmark_v2_report.json)
uv run python -m src.evaluation.benchmark_v2 --no-ollama [--estrito]   # --estrito: falha com Trecho não julgado no top-k
uv run python -m src.evaluation.gate --report data/benchmark/baseline_report.json \
  --baseline eval/baselines/benchmark_offline.json --config eval/gates.toml

# Comparação de modelos de embeddings (issue #15; sem cache de vetores, o e5-large leva cerca de 19 min para indexar)
uv run python -m src.evaluation.comparacao_embeddings [--modelos E0 E1 E2] [--texto-original]

# Comparação de modelos locais (issue #55; ver eval/modelo_local/README.md). O juiz é às cegas:
# exportar-cego gera lotes em data/modelo_local/juiz_cego/, subagentes do Claude os julgam, importar-cego confere os controles
uv run python -m src.evaluation.modelo_local congelar|gerar|ferramentas|exportar-cego|importar-cego|bertscore|relatorio
uv sync --group modelo-local   # bert-score e PyTorch para CPU, só para o BERTScore

# Comparação de frameworks de guardrail (issue #52; Ollama local; ver eval/comparacao_guardrails/README.md)
uv sync --group guardrails-frameworks
uv run python -m src.evaluation.comparacao_guardrails casos|respostas|fundamentacao|fundamentacao-reais|abstencao|relatorio

# Sistema multiagentes (issue #99): demonstração, interface de teste e avaliação (eval/multiagentes/)
uv run python -m src.demo_multiagentes [--sem-llm]
uv sync --group interface && uv run python -m src.interface.gradio_app
uv run python -m src.evaluation.multiagentes roteamento|busca|continuacao|compostas --split dev [--sem-llm]
# Latência do Chat geral por etapa (issue #107; critérios em eval/multiagentes/latencia_criterios.md)
uv run python -m src.evaluation.multiagentes latencia --split dev --rotulo <nome> [--paralelo]

# Projetor de contexto e Fatos do Usuário (issue #112; exige o Ollama; critérios em eval/projetor/criterios.md)
uv run python -m src.evaluation.projetor extracao|selecao|resposta --split dev
# Escolha dos fatos (issue #225): selecao --split dev2 com CULTIVA_FATOS_ESCOLHA=reescrita|reescrita_v2|chamada

# Camada LLM do portão de sinal de alerta (issue #143; eval/alerta/criterios.md; exige o Ollama)
uv run python -m src.evaluation.alerta casos|comuns|risco|mistos --rotulo <nome> [--com-alerta] [--split dev | --conjunto dev]

# Guardrail de prescrição (issue #39) e redação final (issue #104); critérios em eval/prescricao/ e eval/redacao/
uv run python -m src.evaluation.prescricao --split dev [--sem-llm]
uv run python -m src.evaluation.redacao responder|resultado --split dev

# Token de teste dos endpoints de chat e de multimodal (issue #108; defina CULTIVA_AUTH_SEGREDO no .env).
# O App usa o JWT do Supabase Auth, validado pelo JWKS com CULTIVA_SUPABASE_URL (issue #167, src/chat/jwt_supabase.py)
uv run python -m src.chat.autenticacao gerar-segredo
uv run python -m src.chat.autenticacao emitir --usuario usuario-teste

# Intenção da mensagem (issue #129; eval/intencao/criterios.md; exige o Ollama; CULTIVA_INTENCAO=false mede o antes)
uv run python -m src.evaluation.intencao medir|resumir --split dev --rotulo <nome>   # resumir: conteúdo desviado, sem o Ollama

# Ações propostas (issue #180; eval/acoes/criterios.md; exige o Ollama; --com-reescrita: a reescrita marca o registro)
uv run python -m src.evaluation.acoes medir --split dev2 --execucao <n> --com-reescrita

# Régua de perguntas reais (issue #118; eval/regua/criterios.md; responder exige o Ollama e grava a cada resposta)
uv run python -m src.evaluation.regua responder|exportar|importar|resultado|calibrar --split dev --rotulo <nome>  # juízes: eval/regua/prompt_juiz.md
# Protocolo da #136: duas execuções, temperatura 0 e semente fixa; depois, média e diferença
uv run python -m src.evaluation.regua responder --split dev --rotulo <nome> --execucao 1 --temperatura 0 --semente 136
uv run python -m src.evaluation.regua execucoes --split dev --rotulo <nome>
# Entre modelos (conjuntos próprios em casos_<split>.json; via_deepseek roda os portões e a prescrição pelo DeepSeek
# e mostra o saldo; exige OLLAMA_BASE_URL=http://127.0.0.1:1, DEEPSEEK_API_KEY e ALLOW_EXTERNAL_LLM=true)
uv run python -m src.evaluation.regua responder --split comparacao --rotulo <nome> --modelo externo
uv run python -m src.evaluation.via_deepseek saldo|alerta|prescricao ...
# Régua grande (issue #229; eval/regua_grande/criterios.md): os mesmos comandos com --regua grande (200 casos no dev, 3 execuções)
uv run python -m src.evaluation.regua responder --regua grande --split dev --rotulo <nome> --execucao 1 --temperatura 0 --semente 136
# --modelo externo: o chat com a escolha do DeepSeek do App (#254); exige ALLOW_EXTERNAL_LLM=true e DEEPSEEK_API_KEY, só com perguntas sintéticas ou reescritas (ADR 0003)

# Contexto oráculo (issue #131; eval/oraculo/criterios.md; responder exige o Ollama; os juízes não leem eval/oraculo/mapa_dos_lotes.json)
uv run python -m src.evaluation.oraculo responder --condicao o|ol
uv run python -m src.evaluation.oraculo lotes|importar|decompor

# Relevância da busca (issue #105; eval/relevancia/; reformulacao e hyde exigem o Ollama)
uv run python -m src.evaluation.relevancia busca|filtro|reformulacao|hyde|roteamento|latencia --split dev
# Filtro de Saúde Física com casos novos (issue #195; eval/relevancia/criterios_195.md; candidatos exige o Ollama)
uv run python -m src.evaluation.filtro_195 dividir|candidatos|lote|desempate|importar|medir [--split dev]

# Exploração com 200 perguntas da internet (eval/exploracao/criterios.md; sem LLM; juízes de relevância às cegas
# por eval/exploracao/prompt_juiz.md): onde faltam fontes e onde a busca erra
uv run python -m src.evaluation.exploracao juntar|buscar|lotes|importar|relatorio

# Consulta em inglês na busca de Saúde Física (issue #222; eval/consulta_ingles/criterios.md; gerar exige o Ollama;
# os juízes de relevância seguem eval/exploracao/prompt_juiz.md; a confirmação já foi rodada, uma vez)
uv run python -m src.evaluation.consulta_ingles gerar|buscar|lotes|importar|relatorio --conjunto dev|confirmacao

# Combinações da busca de Saúde Física (issue #228; eval/busca_saude_fisica/criterios.md; gerar exige o Ollama;
# a busca é montada por src/retrieval/busca_saude_fisica.py, o mesmo módulo do produto)
uv run python -m src.evaluation.busca_saude_fisica gerar|buscar|lotes|importar|relatorio --conjunto dev|confirmacao

# População do Trecho em Nutrição (issue #202; eval/populacao/criterios.md; rotular exige o Ollama; filtro desligado)
uv run python -m src.evaluation.populacao rotular|aplicar|dividir|candidatos|lote|desempate|importar|medir [--split dev]

# Golden set de Saúde Física (issue #98; informativo; --incluir-test para ler o holdout)
uv run python -m src.evaluation.golden_saude_fisica validar [--incluir-test]
uv run python -m src.evaluation.golden_saude_fisica estatisticas [--incluir-test]
uv run python -m src.evaluation.golden_saude_fisica avaliar --split dev [--sem-llm | --respostas <arquivo.json>]

# Golden set de Estudos (issue #58; informativo; --incluir-test para ler o holdout)
uv run python -m src.evaluation.golden_estudos validar [--incluir-test]
uv run python -m src.evaluation.golden_estudos estatisticas [--incluir-test]
uv run python -m src.evaluation.golden_estudos avaliar --split dev [--incluir-test] [--sem-llm]

# Resumo semanal sincronizado (issue #181; 10 semanas sintéticas em eval/resumo_semanal/)
uv run python -m src.evaluation.resumo_semanal [--com-ollama]

# Demonstração da entrega (regrava entrega_semanal/ com --salvar-artefatos)
uv run python -m src.demo_entrega --salvar-artefatos

# Áudio (issue #155; eval/multimodal/criterios_audio.md): transcrição local com o faster-whisper (grupo opcional)
uv sync --group audio
uv run python -m src.evaluation.audio amostrar|wer|termos|risco|longo --split dev --modelo small|medium   # CORAA fica em data/coraa/ (CC BY-NC-ND)

# Demonstração da entrega multimodal (issue #97; regrava entrega_multimodal/; exige o Ollama)
uv run python -m src.demo_multimodal --salvar-artefatos

# Experimento no Langfuse (opcional; exige uv sync --group observabilidade e as variáveis do .env.example)
uv run python -m src.evaluation.langfuse_experimento --config completo --split dev

# Operação em produção (src/operacao; infra/README.md, seção Monitoramento e alertas). Precisam das chaves do Langfuse de produção:
uv run python -m src.operacao.limites [--estado .estado/limites.json]   # alertas por limite (workflow Monitoramento, de hora em hora)
uv run python -m src.operacao.drift                                      # drift da semana contra as 4 anteriores (workflow Drift)
uv run python -m src.operacao.vigia --teste                              # mensagem de teste pelo Telegram; --loop 300 é o serviço da VPS

# Deploy na VPS (issue #160; passo a passo, índice vetorial calculado fora da VPS e Funnel em infra/README.md).
# Automático a cada push na main, que só recebe PR com o CI verde (issue #163, .github/workflows/deploy.yml): a imagem vai
# para o GHCR e a VPS roda infra/atualizar.sh, que volta para a tag anterior se a nova não ficar saudável. À mão:
bash ~/cultiva/infra/atualizar.sh <tag>                  # na VPS; rollback pelo GitHub: Actions > Rollback (ref main)
docker compose -f infra/docker-compose.yml up -d --build  # desenvolvimento, construindo a imagem

# Checagem por regras de que a frase decorre da citação (issue #135; fora do produto, sem LLM; eval/fundamentacao/entailment_criterios.md)
uv run python -m src.evaluation.entailment_regras --split dev [--versao regras-v1|regras-v2]
# Verificadores com LLM da mesma issue (fora do produto; reprovados no dev). Rodam no Ollama ou por NLI
uv run python -m src.evaluation.exagero --split todos [--prompt exagero-v4]

# Lacunas do corpus registradas pelos chats (issue #106; material interno, não cole em issues)
uv run python -m src.chat.lacunas exportar [--area saude_fisica] [--desde 2026-12-01] [--saida <arquivo>]
```

Corpus:

```bash
python3 -m venv corpus/.venv
corpus/.venv/bin/python -m pip install -r corpus/scripts/requirements.txt

# Verificação de integridade/rastreabilidade de todas as fontes (não aprova conteúdo)
corpus/.venv/bin/python corpus/scripts/verify_corpus.py

# Regenerar Markdown + relatório de UMA fonte (id do manifest.yaml)
corpus/.venv/bin/python corpus/scripts/convert_pdfs.py --source <id> --overwrite

# Regenerar candidatos em PDF que ainda sejam kind: original_only (sem Trechos)
corpus/.venv/bin/python corpus/scripts/convert_pdfs.py --candidatos --overwrite

# Regenerar uma fonte HTML ou JATS (kind: html ou jats; exige approval_status pendente)
corpus/.venv/bin/python corpus/scripts/convert_html.py --source <id> --overwrite
corpus/.venv/bin/python corpus/scripts/convert_jats.py --source <id> --overwrite

# Primeira execução / originais ou modelo OCR ausentes
corpus/.venv/bin/python corpus/scripts/convert_pdfs.py --download --download-ocr

# Regenerar os Trechos JSONL (todas as fontes ou uma)
corpus/.venv/bin/python corpus/scripts/prepare_rag.py [--source <id>]

# Coletor de fontes (issue #106): domínios permitidos, busca (só registro), coleta e catalogação como pendente
corpus/.venv/bin/python corpus/scripts/coletar_fonte.py dominios|verificar-url <url>
corpus/.venv/bin/python corpus/scripts/coletar_fonte.py buscar --base europepmc|pubmed --consulta "..." --area saude_fisica
corpus/.venv/bin/python corpus/scripts/coletar_fonte.py coletar --area <área> --id <id> --versao <v> --tipo <source_type> \
  --url <url> --formato pdf|--pmcid PMC...|--iris-handle 10665/... [--declarar-derivados]
corpus/.venv/bin/python corpus/scripts/coletar_fonte.py catalogar --arquivo corpus/<área>/originais/<arquivo> --id <id> ... --url <url oficial>
```

Após cada alteração documental, rode `git diff --check`. `corpus/.venv/`, `corpus/.cache/` (modelo OCR `por.traineddata`, verificado por SHA-256) e `data/vector_store/` são ignorados pelo Git.

## Arquitetura do pipeline de corpus

O fluxo atravessa vários arquivos, encadeados por hashes:

1. **`corpus/manifest.yaml`**: catálogo único (`version: 1`, `sources`). `area: saude_fisica` marca as fontes de Saúde Física; `kind: html` marca páginas HTML convertidas e `kind: jats` artigos em JATS XML do Europe PMC (`convert_jats.py`, usado no ACSM 2026); os dois geram Trechos por seção (`pagina_pdf` nulo, id `<fonte>-s###-NN`). Fontes do pipeline de Nutrição declaram `id`, `source`, `license`, `version`, `sha256`, `pdf_pages`, caminhos (`original_path`, `markdown_path`, `report_path`, `conversion_config`) e status (`conversion_status`, `approval_status`, `intended_use_license_review`). Fontes `kind: original_only` não entram nos Trechos/RAG; podem ter Markdown candidato à revisão, ligado ao original e ao relatório por hash. Não crie `sources.yaml`. Os scripts **leem** o manifesto e nunca alteram as entradas existentes; só o coletor (`coletar_fonte.py`, issue #106) **acrescenta** entradas novas, sempre `kind: original_only` e `approval_status: pendente`, inserindo o texto antes dos comentários do fim e conferindo que o resto ficou igual.
2. **`corpus/nutricao/originais/*.pdf`**: bytes preservados. O hash precisa corresponder ao manifesto, e os originais nunca são sobrescritos.
3. **`corpus/scripts/config/<fonte>.yaml`**: decisões por fonte, vinculadas ao SHA-256 do PDF (`sparse_page_decisions`, `ocr_regions`, `page_overrides`, `replacements`, `page_notes`, `strip_false_strikethrough_pages`, `restore_case_from_native`). Substituições estritas falham se o trecho esperado mudar.
4. **`corpus/scripts/ajustes/*.md`**: transcrições manuais de páginas problemáticas, referenciadas em `page_overrides`.
5. **`convert_pdfs.py`** gera `nutricao/markdown/<nome>.md`, com `<!-- PDF_PAGE: N -->`, âncora `pagina-pdf-NNN` e link `...pdf#page=N` em cada página física (base 1, sem imagens exportadas). Também gera `nutricao/relatorios/<nome>.json`, com diagnóstico por página, OCR bruto, cobertura lexical (limiar de 98%, apenas diagnóstico) e hashes do PDF, Markdown, script, config e ajustes.
6. **`prepare_rag.py`** limpa o Markdown e gera os Trechos na pasta `rag/` da área da fonte (`nutricao/rag/*.jsonl`, `saudefisica/rag/*.jsonl`) (cerca de 1.000 caracteres, sem atravessar página nem seção), no formato de `corpus/schemas/trecho.schema.json`. Copia o `approval_status` do manifesto; `scripts/config/rag.yaml` define `skip_pages` e descartes por fonte. Registra em `nutricao/rag/geracao.json` os hashes do JSONL, do `.md`, do script e da seção da fonte no `rag.yaml`.
7. **`verify_corpus.py`** recalcula os hashes e falha se: o PDF divergir; o **Markdown for editado após a conversão**; `convert_pdfs.py`, a configuração ou um ajuste mudar sem regeneração; marcadores/links de página faltarem ou estiverem fora de ordem; ou houver imagem `![]()`. Também confere formato (PDF, HTML ou JATS XML) e hash dos originais `kind: original_only` e, quando declarados, dos Markdown e relatórios candidatos; informa originais ainda indisponíveis. Com `acquisition_log` (fontes do coletor da #106), confere que o registro da coleta existe e traz o mesmo id e SHA-256. Chama `verify_trechos.py`, que exclui fontes `original_only` do RAG e falha se um JSONL faltar, foi editado à mão ou ficou para trás em relação ao `.md`, ao `prepare_rag.py` ou ao `rag.yaml`, se um campo copiado do manifesto (como `approval_status` e `licenca`) divergir, ou se `pagina_pdf` sair do intervalo do PDF. Ele não exige nenhum status.

Consequências práticas:

- Ao mudar qualquer campo de uma fonte no manifesto (inclusive o `approval_status`), o `prepare_rag.py` ou o `rag.yaml`, regenere os Trechos no mesmo PR; senão o `verify_corpus.py` falha.
- Correções de transcrição devem ir para `config/` ou `ajustes/` e ser seguidas de `--source <id> --overwrite`. Edições diretas no `.md` quebram a verificação e são perdidas na regeneração.
- Qualquer mudança em `convert_pdfs.py` invalida os relatórios de **todas** as fontes até que sejam regeneradas: as de Nutrição (`--overwrite`, com as aprovadas passando por `pendente`) e os candidatos de Saúde Física (`--candidatos --overwrite`, issue #87). Faça isso também depois de mesclar a `main` se ela trouxe mudança no script.
- `restore_case_from_native: true` (hoje no Guia, issue #27, e na SBME, issue #72) devolve ao Markdown a caixa do texto nativo do PDF, que o `to_markdown` do PyMuPDF perde em versaletes e em inícios de frase. A caixa do nativo só é usada quando é regular e nunca rebaixa uma maiúscula correta.
- Há um único status de aprovação por fonte, `approval_status` (`pendente` ou `aprovado`), que vive só no manifesto (decisão de 06/11/2026; veja `corpus/README.md`). `convert_pdfs.py` se recusa a converter fonte com `approval_status` diferente de `pendente`, para não regenerar uma fonte aprovada por engano, e o verificador não exige nenhum status.
- Para incluir uma nova fonte, siga a seção "Como incluir outro documento" em [corpus/README.md](corpus/README.md). Não copie a licença de outra fonte e use `pendente` quando ela for desconhecida.

## CI e avaliação

- Obrigatórios no CI: ruff, pytest e `verify_corpus.py`. O job "Gates de avaliação" é informativo: benchmark v1 determinístico e `gate.py` contra o baseline da branch de destino (regressão máxima de 5 p.p., guardrail legal em 100%). Em PR, só roda quando o PR mexe no que muda o resultado (filtro de caminhos no job `mudancas`); no push da `develop` e da `main`, sempre. Módulo novo importado pelo benchmark ou pelo gate entra no filtro (`tests/test_ci_filtro_avaliacao.py` confere). Detalhes do job, do cache de vetores e dos gates de risco e de abstenção: `docs/agentes/estado-do-codigo.md`, seção CI.
- Mudanças que alterem as métricas atualizam `eval/baselines/benchmark_offline.json` com justificativa no PR.
- Mudar Trechos, modelo de embeddings, prefixos ou parâmetros do HNSW gera uma coleção nova no ChromaDB; os vetores vêm do cache por modelo e texto (`EMBEDDING_CACHE_PATH`). No CI, as notas do reranker também ficam em cache (`RERANKER_CACHE_PATH`, desligado no produto).
- Ao aprovar ou reprovar uma fonte, regenere os Trechos, o benchmark e os artefatos da demonstração.
- Se o teste de recall do HNSW falhar depois de o corpus crescer, aumente `ef_search` em vez de afrouxar o teste.

## Inconsistência conhecida

[docs/contexto-projeto.md](docs/contexto-projeto.md) (03/11/2026) está desatualizado em relação ao corpus:

- afirma `sources: []`, que os diretórios ainda não existem e que `src/` e `eval/golden/` contêm só placeholders;
- propõe `originais/<id>/<versao>/documento.<ext>`, mas o layout implementado é plano (`originais/<nome>.pdf`), com a versão registrada no manifesto e no nome do arquivo.

Use `corpus/README.md` e `manifest.yaml` como referência do estado atual. Não altere o contexto sem pedido.

## Agent skills

Configuração lida pelas skills de engenharia (mattpocock/skills) de quem as usa. Não muda o fluxo de quem não usa.

### Issue tracker

Issues e specs no GitHub Issues deste repositório, com os modelos de `.github/ISSUE_TEMPLATE/`. Ver `docs/agents/issue-tracker.md`.

### Triage labels

Sem rótulos de triagem: use os rótulos que o repositório já tem. Ver `docs/agents/issue-tracker.md`.

### Domain docs

Contexto único: `GLOSSARY.md` na raiz e ADRs em `docs/adrs/`. Ver `docs/agents/domain.md`.
