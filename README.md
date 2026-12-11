# CultivaProjetoFase1: sistema multiagentes de apoio educativo (Nutrição e Saúde Física)

Projeto **CULTIVA**, um aplicativo que usa IA para ajudar jovens adultos e estudantes (18+) a transformar bons hábitos em decisões simples e sustentáveis, sem substituir o profissional de saúde. Alinhado aos ODS 3 (Saúde e Bem-Estar) e 4 (Educação de Qualidade).

Este repositório é o backend de IA do CULTIVA. A IA **não diagnostica nem prescreve**: pedidos individuais de dieta ou treino são tratados como tais, respeitando a Lei 8.234/1991 (nutricionistas) e a Lei 9.696/1998 (educação física). Toda resposta factual cita fontes aprovadas do corpus, e o que o corpus não cobre vira um "não sei" explícito.

Os requisitos (RN, RF-A, RF-IA, RNF) e a arquitetura geral ficam no repositório [Documentacao-Cultiva](https://github.com/Cultiva-Challenge-2-Residencia-IA/Documentacao-Cultiva). A arquitetura ali é uma proposta provisória, ainda não validada pela equipe.

## Estado atual

- **Agente de Nutrição:** RAG híbrido (BM25 e ChromaDB com `multilingual-e5-large`, combinados por RRF), tabela TACO e grafo causal. Todas as 31 fontes de Nutrição com Trechos estão aprovadas, inclusive as 10 que estavam pendentes (aprovadas em 03/12/2026).
- **Agente de Saúde Física:** 29 fontes aprovadas (issue #115), com reranker cross-encoder e guardrail da Lei 9.696/1998.
- **Orquestração (ADR 0005):** o Chat geral (grafo em LangGraph com Orquestrador e Sincronizador) e os Chats de área, com Histórico, Fatos do Usuário e portões de segurança antes de qualquer agente: risco (léxico e camada LLM local), sinal de alerta, prompt injection e máscara de dados pessoais.
- **Multimodal:** PDF, rótulo e foto de documento enviados pelo usuário, só em memória (RNF26), com citação literal por página e confirmação antes de salvar.
- **Modelo:** LLM local pelo Ollama (`gemma4:e4b`, reserva `qwen2.5:7b`, ADR 0004). O DeepSeek só é usado quando a pessoa o escolhe, com liberação explícita (`ALLOW_EXTERNAL_LLM`, ADR 0003); sem LLM, a síntese é extrativa e determinística.
- **Deploy:** a API roda num container numa VPS, com o LLM no Ollama de um computador com GPU, acessado por uma tailnet privada (issue #160, `infra/README.md`).
- **Limites:** o portão de risco cobre só texto, e o léxico e a mensagem de acolhimento foram revisados pela equipe, sem profissional de saúde.

Detalhe de cada módulo, decisões e números: [`docs/agentes/estado-do-codigo.md`](docs/agentes/estado-do-codigo.md). Os números de cada avaliação ficam no `resultados.md` da pasta correspondente em `eval/`.

## Mapa do repositório

| Pasta | Conteúdo |
| --- | --- |
| `corpus/` | Manifesto (`manifest.yaml`), originais, Markdown, Trechos, scripts de conversão e o coletor de fontes (`coletar_fonte.py`). Regras em [`corpus/README.md`](corpus/README.md). |
| `src/rag/`, `src/retrieval/` | Contrato do Trecho (ADR 0002), gate de aprovação, busca híbrida, cache de vetores, reranker, TACO, grafo causal, "não sei" e checagem de citações. |
| `src/orquestrador/`, `src/agents/`, `src/agent/` | Grafo principal, reescrita, roteamento, Agentes de Nutrição e Saúde Física, cliente do LLM e guardrails legais. |
| `src/guardrails/` | Risco, sinal de alerta, prompt injection e máscara de dados pessoais. |
| `src/chat/`, `src/api.py` | Serviço dos chats, Histórico, autenticação por token e endpoints FastAPI. |
| `src/multimodal/` | PDF e foto enviados pelo usuário. |
| `src/interface/` | Interface Gradio de teste dos chats. |
| `src/evaluation/`, `eval/` | Benchmarks, régua de perguntas reais, golden sets e resultados. `eval/holdouts.sha256.json` protege os conjuntos `test`. |
| `docs/` | ADRs (0001 a 0006), documentos de entrega, agentes e RIPD. |
| `entrega_semanal/`, `entrega_multimodal/` | Artefatos regravados pelas demonstrações. |

Vocabulário em [`GLOSSARY.md`](GLOSSARY.md), fluxo de contribuição em [`CONTRIBUTING.md`](CONTRIBUTING.md), padrões de revisão em [`CODING_STANDARDS.md`](CODING_STANDARDS.md) e regras de trabalho em [`AGENTS.md`](AGENTS.md).

## Como executar

Requisitos: Python 3.11+ e [uv](https://docs.astral.sh/uv/). Para o LLM local, o [Ollama](https://ollama.com) com `ollama pull gemma4:e4b qwen2.5:7b`. Copie `.env.example` para `.env` e ajuste o que precisar.

Na primeira execução, o projeto baixa os modelos de embeddings e de reranqueamento (cerca de 3,3 GB) para `~/.cache/fastembed`, ou para `FASTEMBED_CACHE_PATH` se definido (issue #196). Se o Hugging Face responder `429 Too Many Requests`, comum em rede compartilhada, espere alguns minutos e tente de novo, ou defina `HF_TOKEN` com um token do Hugging Face.

### 1. Instalar e verificar o corpus

```bash
uv sync
python3 -m venv corpus/.venv && corpus/.venv/bin/python -m pip install -r corpus/scripts/requirements.txt
corpus/.venv/bin/python corpus/scripts/verify_corpus.py
```

### 2. Testes e lint

```bash
uv run ruff check .
uv run pytest -q    # usa um modelo de embeddings de teste; cerca de 30 s
```

### 3. Demonstrações

```bash
# Demonstração da entrega de Nutrição (artefatos e consultas completas)
uv run python -m src.demo_entrega

# Sistema multiagentes (Chat geral e Chats de área); --sem-llm usa a síntese extrativa
uv run python -m src.demo_multiagentes [--sem-llm]

# Entrega multimodal (PDF, rótulo e foto; exige o Ollama)
uv run python -m src.demo_multimodal
```

### 4. Interface de teste e API

```bash
# Interface Gradio dos chats
uv sync --group interface && uv run python -m src.interface.gradio_app

# Consulta pela CLI
uv run python -m src.api "Como a fibra solúvel da aveia age para reduzir o colesterol LDL?"

# Servidor FastAPI (Swagger em http://localhost:8000/docs)
uv run uvicorn src.api:app --reload
```

Os endpoints `/chat/geral`, `/chat/nutricao` e `/chat/saude-fisica` exigem `Authorization: Bearer <token>`. Para gerar um token de teste, defina `CULTIVA_AUTH_SEGREDO` no `.env` e rode `uv run python -m src.chat.autenticacao gerar-segredo` e depois `emitir --usuario usuario-teste`. Em desenvolvimento local, `CULTIVA_AUTH_DESLIGADA=true` dispensa a autenticação.

### 5. Benchmarks

```bash
# Benchmark offline, determinístico, sem LLM
uv run python -m src.evaluation.run_benchmark --no-ollama --ablation

# Benchmark v2 (Trecho e página esperados)
uv run python -m src.evaluation.benchmark_v2 --no-ollama
```

A lista completa de avaliações (roteamento, busca, projetor, alerta, prescrição, régua, relevância, golden de Saúde Física) está no [`CLAUDE.md`](CLAUDE.md), com os critérios em cada pasta de `eval/`.

## Detalhes técnicos relevantes

- **Embeddings e banco vetorial:** `intfloat/multilingual-e5-large` (1024 dimensões, cosseno), local pelo fastembed ([ADR 0006](docs/adrs/0006-provedor-embeddings-e-banco-vetorial.md)). ChromaDB persistente em `data/vector_store/chroma_db`, com coleção versionada pela impressão digital do conteúdo. A primeira indexação leva cerca de 19 minutos em CPU; as seguintes reaproveitam o cache de vetores (`uv run python -m src.retrieval.precalcular_vetores`).
- **Reranker:** `jinaai/jina-reranker-v2-base-multilingual`, cerca de 1,1 GB, baixado na primeira pergunta de Saúde Física. Antes de uma demonstração, baixe-o com `uv run python -m src.retrieval.reranker_cruzado`. A licença é CC BY-NC 4.0 (só pesquisa e avaliação): uso comercial exige trocar `RERANKER_MODELO`, por exemplo pelo `BAAI/bge-reranker-v2-m3` (Apache-2.0).
- **Gate de aprovação:** só fontes `aprovado` entram no índice, na demonstração e no benchmark. Para testar com as pendentes, use `CULTIVA_INCLUIR_PENDENTES=true`.
- **Chamadas ao Ollama:** feitas com streaming e sem teto de tempo total; a chamada só desiste após `OLLAMA_INATIVIDADE` segundos sem resposta (issue #128).
- **Observabilidade:** Langfuse opcional, desligado por padrão e no CI (`uv sync --group observabilidade`, ADR 0003). Só o golden set sintético vai para a nuvem.
- **CI:** ruff, pytest e `verify_corpus.py` são obrigatórios; o job "Gates de avaliação" é informativo.

## Documentos de entrega

- [`docs/entrega-rag-nutricao.md`](docs/entrega-rag-nutricao.md): RAG de Nutrição (artefatos, chunking, embeddings, banco vetorial, arquitetura e ingestão).
- [`docs/entrega-semana-3-llm-x-rag.md`](docs/entrega-semana-3-llm-x-rag.md): comparação entre LLM sem RAG, RAG atual, contexto oráculo e síntese extrativa.
- [`entrega_multimodal/demonstracao.md`](entrega_multimodal/demonstracao.md): demonstração multimodal.
