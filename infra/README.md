# Deploy da API numa VPS (issue #160)

A API (`src/api.py`) roda num container numa VPS. O LLM (`gemma4:e4b`, ADR 0004) roda no Ollama de um computador com GPU, e os dois se falam por uma tailnet privada (Tailscale). Só os caminhos autenticados da API ficam expostos na internet, pelo Tailscale Funnel.

```
App (Expo) -> Edge Functions do Supabase -> HTTPS (Funnel, só /chat) -> VPS: API em 127.0.0.1:8000
                                                                           |  tailnet
                                                                           v
                                                       Computador com GPU: Ollama :11434
```

Esta página não traz endereços, URLs da tailnet nem segredos (CONTRIBUTING.md). Eles ficam no `.env` da VPS e nos secrets do Supabase.

## O que fica onde

| Parte | Onde | Observação |
|---|---|---|
| Código e dependências | Imagem (`infra/Dockerfile`) | Python 3.11 como o CI, `uv sync --frozen --no-dev`, modelo OCR conferido pelo SHA-256 |
| Índice vetorial (`data/vector_store`) | Pasta do host (`CULTIVA_VETORES_DIR`, padrão `/srv/cultiva/vector_store`) | Calculado fora da VPS (abaixo) |
| Histórico e rastreabilidade (SQLite) | Volume `estado` | Dados pessoais: não saem da VPS sem decisão da equipe |
| Modelos do fastembed (e5-large e reranker, cerca de 3,3 GB) | Volume `modelos` | Baixados do Hugging Face na primeira subida |
| LLM | Ollama no computador com GPU | Fora do ar, a API responde com a síntese extrativa |

## Requisitos da VPS

- Linux x86_64 ou ARM com Docker e o plugin Compose.
- 8 GB de RAM e swap de 4 GB. Medido em 05/12/2026: 1,8 GB depois da subida e 3,8 GB depois do primeiro chat, com os Agentes de Nutrição e de Saúde Física carregados.
- Cerca de 10 GB de disco (imagem, modelos e índice).

## Passo a passo

### 1. Tailnet

1. Instale o Tailscale na VPS e no computador com GPU e entre na mesma tailnet.
2. No computador com GPU, o Ollama precisa aceitar conexões vindas da tailnet. Ele recusa com 403 pedidos cujo `Host` não seja `localhost`, um IP ou o nome da própria máquina, então o `OLLAMA_BASE_URL` da VPS usa o **IP da tailnet** do computador com GPU, e não o nome MagicDNS.
3. Para a conexão ser direta e não passar pelo relay do Tailscale, libere a entrada UDP 41641 no firewall da VPS. A porta só aceita tráfego WireGuard autenticado.
4. Restrinja, na política da tailnet, o acesso à porta 11434 do computador com GPU à VPS.

### 2. Índice vetorial calculado fora da VPS

Indexar o corpus inteiro na VPS estoura 8 GB de RAM (o processo chegou a 7,5 GB e foi encerrado por falta de memória). O nome da coleção do ChromaDB inclui uma impressão digital do corpus, então o índice precisa ser calculado a partir do **mesmo commit** que vai rodar na VPS:

```bash
# Em CPU leva horas; na GPU, cerca de 2 min para os 8.450 Trechos (exige o onnxruntime-gpu no lugar do onnxruntime)
uv run python -m src.retrieval.precalcular_vetores --todas
rsync -az data/vector_store/ <usuario>@<vps>:/srv/cultiva/vector_store/
```

Com o cache de vetores (`vetores_cache.sqlite3`) na pasta, a API só monta a coleção na subida, sem rodar o modelo de embeddings sobre o corpus. Refaça este passo sempre que os Trechos mudarem.

### 3. Código e `.env`

```bash
# Na VPS, com o código do commit desejado em ~/cultiva
cp .env.example .env && chmod 600 .env
```

No `.env`:

- `CULTIVA_AUTH_SEGREDO`: segredo novo, com pelo menos 32 caracteres (`uv run python -m src.chat.autenticacao gerar-segredo`). É o mesmo valor que vai para os secrets do Supabase.
- `CULTIVA_AUTH_DESLIGADA=false`.
- `OLLAMA_BASE_URL=http://<ip-da-tailnet-do-computador-com-gpu>:11434`.
- `LLM_PROVIDER=ollama` e `ALLOW_EXTERNAL_LLM=false` (ADR 0003).
- Langfuse desligado, ou ligado só com dados sintéticos (ADR 0003).

### 4. Subir a API

```bash
docker compose -f infra/docker-compose.yml up -d --build
docker compose -f infra/docker-compose.yml ps        # healthy em cerca de 80 s com o índice pronto
curl -s http://127.0.0.1:8000/health
```

O container usa a rede do host para resolver os nomes da tailnet, e a API escuta só em `127.0.0.1:8000`.

### 5. Exposição pública (Funnel)

Exponha só os caminhos que exigem token:

```bash
sudo tailscale funnel --bg --set-path /chat http://127.0.0.1:8000/chat
```

`/health`, `/docs`, `/consult` e `/feedback` ficam acessíveis só pela tailnet. Os caminhos `/multimodal` ficam fora até exigirem token (issue #161).

Teste de fora:

```bash
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://<nome-da-vps>.<tailnet>.ts.net/chat/geral   # 401
```

## Operação

- **Atualizar:** traga o código novo para `~/cultiva` e rode `docker compose -f infra/docker-compose.yml up -d --build`. Se os Trechos mudaram, refaça o passo 2 antes.
- **Logs:** `docker compose -f infra/docker-compose.yml logs -f api`.
- **Computador com GPU desligado:** a API continua respondendo, com a síntese extrativa e citando as fontes; o `/health` mostra `ollama_available: false`.
- **Backup do Histórico:** cópia periódica do volume `estado` (`sqlite3 ... ".backup ..."`) para uma máquina da equipe. São dados pessoais: não vão para o Git nem para armazenamento externo.
- **Coleções antigas:** cada mudança nos Trechos cria uma coleção nova no ChromaDB e as antigas continuam no disco. Apague a pasta `chroma_db` e recopie o índice quando o disco pesar.
