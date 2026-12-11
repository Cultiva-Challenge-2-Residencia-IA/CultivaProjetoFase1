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
- `CULTIVA_SUPABASE_URL`: URL do projeto Supabase. A API valida o JWT da sessão do app pelo JWKS (issue #167), e o app chama a API direto, sem Edge Function. `CULTIVA_LIMITE_POR_MINUTO` (padrão 6, por Usuário) e `CULTIVA_CORS_ORIGENS` (vazio por padrão) completam a configuração. Os `POST /multimodal/...` exigem o mesmo token.
- `OLLAMA_BASE_URL=http://<ip-da-tailnet-do-computador-com-gpu>:11434`.
- `ALLOW_EXTERNAL_LLM=false` (ADR 0003). Para oferecer o DeepSeek (escolha no chat e leitura de documentos), `ALLOW_EXTERNAL_LLM=true` com `DEEPSEEK_API_KEY`, (adendos de 11/12/2026 ao ADR 0003). Não há reserva automática: com o computador do Ollama fora e sem a escolha, o chat responde 503.
- Langfuse: desligado, ou, para observar a produção (ADR 0003, decisão 8), `CULTIVA_LANGFUSE=true`, `LANGFUSE_PUBLIC_KEY` e `LANGFUSE_SECRET_KEY` de um projeto próprio de produção, `LANGFUSE_BASE_URL` e `ALLOW_EXTERNAL_LANGFUSE=true`. Em produção os traces levam só metadados; o texto mascarado só vem dos usuários que aceitarem compartilhar no app. Deixe `LANGFUSE_TEXTO_DO_CHAT` no padrão (`consentimento`). O deploy grava o commit no arquivo `RELEASE`, que vira a versão dos traces.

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
sudo tailscale funnel --bg --set-path /multimodal http://127.0.0.1:8000/multimodal   # importação de documentos
```

`/health`, `/docs`, `/consult` e `/feedback` ficam acessíveis só pela tailnet. Os caminhos `/multimodal` ficam fora até exigirem token (issue #161).

Teste de fora:

```bash
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://<nome-da-vps>.<tailnet>.ts.net/chat/geral   # 401
```

## Deploy automático (issue #163)

O workflow `.github/workflows/deploy.yml` roda a cada push na `main` (e manualmente, em Actions > Deploy > Run workflow). A `main` só recebe merge de PR com os checks obrigatórios verdes; o trabalho do dia a dia entra na `develop`, que não tem deploy. O gatilho é `push`, e não `workflow_run` do CI, porque o `workflow_run` roda com a ref da branch padrão (`develop`) e o ambiente `producao` só aceita a `main`.

1. constrói a imagem uma vez no runner e a publica no GHCR (`ghcr.io/<organização>/cultiva-api`) com as tags `<commit de 12 caracteres>` e `main`; a imagem leva o arquivo `RELEASE` com o commit, que a API registra como a versão dos traces. Em paralelo, o Trivy lista as vulnerabilidades críticas e altas com correção, só como informação (não barra o deploy);
2. calcula no runner só os vetores dos Trechos novos ou alterados (`precalcular_vetores --todas`, com o cache salvo entre execuções; a primeira execução, sem cache das duas áreas, calcula o corpus inteiro em CPU e pode levar horas);
3. entra na tailnet com um nó efêmero (`tag:ci`);
4. envia só `infra/` para `~/cultiva/infra` e o cache de vetores para `/srv/cultiva/vector_store`, sem tocar no `.env`. O código vem na imagem, e nada é construído na VPS;
5. entra no GHCR na VPS com o token do job (que expira junto com ele) e roda `infra/atualizar.sh <tag>`: baixa a imagem, sobe a tag e espera o `healthcheck` por até 15 min. **Se a tag nova não ficar saudável, o script volta sozinho para a anterior** e o job falha. A tag em uso fica em `~/cultiva/TAG_ATUAL`, e a anterior em `~/cultiva/TAG_ANTERIOR`.

Na primeira vez com o GHCR, a imagem construída antes na VPS (`cultiva-api:local`) é guardada como a tag `pre-ghcr` e serve de destino do rollback.

**Rollback à mão:** em Actions > Deploy > Run workflow, informe a tag anterior (o `TAG_ANTERIOR` da VPS, ou a lista de pacotes do repositório). Nesse modo a imagem não é construída e os vetores não são recalculados; o cache de vetores só cresce, então uma versão antiga do código o aproveita. Direto na VPS: `bash ~/cultiva/infra/atualizar.sh <tag>`.

Configuração, uma vez só:

- **Tailscale:** na política da tailnet, declare `tag:ci` em `tagOwners` e permita `tag:ci` só na porta 22 da VPS. Crie um OAuth client (Settings > OAuth clients) com escrita em *Auth Keys* e a tag `tag:ci`.
- **Chave de deploy:** gere um par só para o deploy (`ssh-keygen -t ed25519 -f cultiva-deploy -N ""`) e acrescente a parte pública ao `~/.ssh/authorized_keys` do usuário da VPS.
- **GitHub:** crie o ambiente `producao` (Settings > Environments), restrito à branch `main`, com:
  - secrets `TS_OAUTH_CLIENT_ID`, `TS_OAUTH_SECRET`, `DEPLOY_SSH_KEY` (a parte privada) e `DEPLOY_KNOWN_HOSTS` (a saída de `ssh-keyscan -t ed25519 <nome-da-vps>` feita de dentro da tailnet);
  - variáveis `DEPLOY_HOST` (o nome da VPS na tailnet) e `DEPLOY_USER`.

## Operação

- **Atualizar:** automático pelo workflow acima. À mão, com a imagem já publicada: `bash ~/cultiva/infra/atualizar.sh <tag>`; se os Trechos mudaram, refaça o passo 2 antes. Para construir a imagem na própria máquina (desenvolvimento): `docker compose -f infra/docker-compose.yml up -d --build`.
- **Logs:** `docker compose -f infra/docker-compose.yml logs -f api`. O `json-file` gira com 5 arquivos de 20 MB, então o disco não enche com os logs.
- **Memória:** o container tem teto de 6 GB (`mem_limit`), contra 3,8 GB medidos depois do primeiro chat; se o kernel o encerrar por falta de memória, o `restart: unless-stopped` o sobe de novo.
- **Computador com GPU desligado:** a API continua respondendo, com a síntese extrativa e citando as fontes; o `/health` mostra `ollama_available: false`.
- **Backup do Histórico:** cópia periódica do volume `estado` (`sqlite3 ... ".backup ..."`) para uma máquina da equipe. São dados pessoais: não vão para o Git nem para armazenamento externo.
- **Coleções antigas:** cada mudança nos Trechos cria uma coleção nova no ChromaDB e as antigas continuam no disco. Apague a pasta `chroma_db` e recopie o índice quando o disco pesar.
