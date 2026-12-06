# Imagem da API (src/api.py) para a VPS. Padrão de imagem do uv (docs.astral.sh/uv/guides/integration/docker):
# dependências numa camada própria, projeto copiado depois, processo sem root.
# O índice vetorial, os modelos do fastembed e os bancos SQLite ficam em volumes (infra/docker-compose.yml).
FROM python:3.11-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.16 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-dev --group observabilidade --no-install-project

# Modelo OCR do Tesseract: mesma URL e SHA-256 do CI (.github/workflows/ci.yml, issue #96).
RUN mkdir -p corpus/.cache/tessdata \
    && curl -fsSL -o corpus/.cache/tessdata/por.traineddata \
       https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/923915d4ced2a7235221788285785a29c4a42d4a/por.traineddata \
    && echo "c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb  corpus/.cache/tessdata/por.traineddata" | sha256sum -c -

COPY . .

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --group observabilidade

RUN useradd --create-home --uid 1000 cultiva \
    && mkdir -p /app/data/vector_store /app/estado /app/modelos \
    && chown -R cultiva:cultiva /app/data /app/estado /app/modelos /app/corpus/.cache

ENV PATH="/app/.venv/bin:$PATH" \
    FASTEMBED_CACHE_PATH=/app/modelos \
    HF_HOME=/app/modelos/hf \
    CULTIVA_HISTORICO_DB=/app/estado/conversas.sqlite3 \
    CULTIVA_TRACEABILITY_DB=/app/estado/traceability.sqlite3

USER cultiva

EXPOSE 8000

# Um worker: os modelos de embeddings e do reranker ficam na memória do processo.
CMD ["uvicorn", "src.api:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
