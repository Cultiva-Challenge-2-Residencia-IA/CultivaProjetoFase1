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

### Rollback

Em Actions > Rollback > Run workflow (`.github/workflows/rollback.yml`), com a ref `main`:

- **`anterior`** (padrão): reimplanta o `TAG_ANTERIOR` da VPS. Como o `atualizar.sh` troca `TAG_ATUAL` e `TAG_ANTERIOR` quando a tag sobe saudável, "anterior" alterna entre as duas últimas tags: rodar duas vezes volta para onde estava.
- **`outra tag`**: reimplanta a tag do campo `tag` (os 12 primeiros caracteres do commit). O job "Versões publicadas" lista no resumo da execução as últimas 10 versões que o Deploy publicou no GHCR e subiu com sucesso (data, tag e PR), para copiar a tag; rodar com "anterior" também mostra essa lista.

O job do rollback usa o ambiente `producao`, por isso só roda com a ref `main` (com outra ref, só a lista aparece). Ele entra na tailnet e na VPS como o Deploy e usa o mesmo grupo de concorrência (`deploy-producao`), então nunca corre junto com um deploy. Falha com mensagem clara se a tag estiver vazia, for inválida (a mesma regra do `atualizar.sh`) ou já estiver no ar, e escreve no resumo a tag de antes e a de depois. Não constrói imagem, não recalcula vetores e não envia `infra/`: a VPS segue com o `infra/` do último deploy, e o cache de vetores só cresce, então uma versão antiga do código o aproveita. Se a tag de destino não ficar saudável, o `atualizar.sh` volta sozinho para a que estava.

**O `.env` da VPS não é revertido:** a troca de imagem volta o código, não a configuração. Se o deploy problemático exigiu variável nova ou mudou alguma, ajuste o `.env` à mão.

Outras formas: Actions > Deploy > Run workflow com a tag (mesmo efeito, sem a lista nem as checagens) ou, direto na VPS, `bash ~/cultiva/infra/atualizar.sh <tag>`.

Configuração, uma vez só:

- **Tailscale:** na política da tailnet, declare `tag:ci` em `tagOwners` e permita `tag:ci` só na porta 22 da VPS. Crie um OAuth client (Settings > OAuth clients) com escrita em *Auth Keys* e a tag `tag:ci`.
- **Chave de deploy:** gere um par só para o deploy (`ssh-keygen -t ed25519 -f cultiva-deploy -N ""`) e acrescente a parte pública ao `~/.ssh/authorized_keys` do usuário da VPS.
- **GitHub:** crie o ambiente `producao` (Settings > Environments), restrito à branch `main`, com:
  - secrets `TS_OAUTH_CLIENT_ID`, `TS_OAUTH_SECRET`, `DEPLOY_SSH_KEY` (a parte privada) e `DEPLOY_KNOWN_HOSTS` (a saída de `ssh-keyscan -t ed25519 <nome-da-vps>` feita de dentro da tailnet);
  - variáveis `DEPLOY_HOST` (o nome da VPS na tailnet) e `DEPLOY_USER`.

## Monitoramento e alertas

Três camadas, todas avisando pelo Telegram só na mudança de situação (alerta novo e normalização, sem repetir):

| Camada | Onde roda | O que confere | Código |
|---|---|---|---|
| Vigia | Container `vigia` na VPS, a cada 5 min | API (`/health`), Ollama fora do ar, saldo do DeepSeek, disco acima de 85%, pouca memória | `src/operacao/vigia.py` |
| Dead man's switch | Healthchecks.io | O vigia o avisa a cada ciclo; se a VPS inteira cair, a ausência do sinal dispara o aviso | `HEALTHCHECKS_URL` |
| Limites e drift | GitHub Actions, de hora em hora e toda segunda-feira | p95 do chat, síntese extrativa, erros do LLM, tokens do DeepSeek, respostas incorretas; drift das perguntas, da busca, das respostas e do provedor | `src/operacao/limites.py`, `src/operacao/drift.py`, `eval/operacao.toml` |

O vigia só alerta depois de 2 verificações seguidas com problema (`VIGIA_FALHAS`), para que a subida de um deploy não gere aviso. Os limites estão em `eval/operacao.toml`, como proposta; com menos de 20 chats na janela, as taxas e o p95 não são julgados (o relatório diz "amostra insuficiente"). Os logs da API saem em JSON, uma linha por pedido, com o id (`X-Request-ID`), a rota, o status e a duração, sem texto de conversa.

Configuração, uma vez só:

1. **Telegram:** crie um bot com o @BotFather (guarde o token), mande uma mensagem para ele e leia o `chat_id` em `https://api.telegram.org/bot<token>/getUpdates`. Num grupo, adicione o bot ao grupo.
2. **Healthchecks.io:** crie um check com período de 5 min e tolerância de 10 min, ligue a integração com o Telegram e copie a URL de ping.
3. **`.env` da VPS:** `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `HEALTHCHECKS_URL` e, se quiser mudar o padrão, `DEEPSEEK_SALDO_MINIMO`. Depois do próximo deploy, confira com `docker compose -f infra/docker-compose.yml exec vigia python -m src.operacao.vigia --teste`: a mensagem de teste tem de chegar.
4. **GitHub (Settings > Secrets and variables > Actions):** secrets `LANGFUSE_PUBLIC_KEY_PROD` e `LANGFUSE_SECRET_KEY_PROD` (as chaves do projeto de **produção** do Langfuse), `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`. Variáveis opcionais: `LANGFUSE_BASE_URL_PROD` (padrão: nuvem dos EUA) e `LANGFUSE_FILTRO_AMBIENTE` (para olhar só um `environment`). Sem as chaves, os workflows avisam e saem sem erro. Os dois rodam na `develop` (a branch padrão, onde o `schedule` vale); teste em Actions > Monitoramento (ou Drift) > Run workflow, e o resumo do job mostra os números lidos.
5. **Langfuse de produção:** em Settings > Models, confirme que o `deepseek-flash` tem preço (regex `deepseek.*`, valores da página oficial do DeepSeek), para o Langfuse calcular o custo de cada chamada.

### O que fazer em cada alerta

| Alerta | Causa provável | O que fazer |
|---|---|---|
| A API não respondeu em /health | Container caiu ou a VPS está sem memória | `docker compose -f infra/docker-compose.yml ps` e `logs --tail 100 api`; se o último deploy é o culpado, rollback (seção "Rollback") |
| O Ollama está fora do ar | Computador com GPU desligado, placa ausente ou tailnet fora | Quem escolheu a IA do Cultiva recebe 503. Ligue o computador e rode `cultiva-gpu-ollama --status`; enquanto isso, quem escolheu a IA externa continua atendido |
| Saldo baixo ou esgotado no DeepSeek | Consumo acima do previsto ou conta sem recarga | Recarregue em platform.deepseek.com; se o consumo está alto, veja o card "Tokens do LLM por dia" e a RN13 |
| Disco ou memória da VPS | Coleções antigas do ChromaDB, logs, imagens antigas | `docker system df`; apague `chroma_db` antigo e recopie o índice (seção "Operação"); confirme a rotação dos logs |
| p95 do chat, síntese extrativa ou erros do LLM acima do limite | Ollama lento ou sem GPU, DeepSeek instável | Veja os cards "Tempo do LLM por modelo" e "Falhas do LLM"; `curl localhost:11434/api/ps` no computador com GPU mostra quanto do modelo está na GPU |
| Resposta marcada como incorreta | Feedback da pessoa (RF-IA15) | Abra o trace pelo `response_id`, reproduza com o golden set e, se for erro do corpus, registre a lacuna |
| Drift (relatório de segunda-feira) | Perguntas novas, busca encontrando menos ou provedor mudou | Veja `docs/agentes/estado-do-codigo.md` e a política de atualização no site (Operação); mudança de provedor: rode a régua contra ele antes de qualquer outra medida |

## Operação

- **Atualizar:** automático pelo workflow acima. À mão, com a imagem já publicada: `bash ~/cultiva/infra/atualizar.sh <tag>`; se os Trechos mudaram, refaça o passo 2 antes. Para construir a imagem na própria máquina (desenvolvimento): `docker compose -f infra/docker-compose.yml up -d --build`.
- **Logs:** `docker compose -f infra/docker-compose.yml logs -f api`. O `json-file` gira com 5 arquivos de 20 MB, então o disco não enche com os logs.
- **Memória:** o container tem teto de 6 GB (`mem_limit`), contra 3,8 GB medidos depois do primeiro chat; se o kernel o encerrar por falta de memória, o `restart: unless-stopped` o sobe de novo.
- **Computador com GPU desligado:** a API continua respondendo, com a síntese extrativa e citando as fontes; o `/health` mostra `ollama_available: false`.
- **Backup do Histórico:** cópia periódica do volume `estado` (`sqlite3 ... ".backup ..."`) para uma máquina da equipe. São dados pessoais: não vão para o Git nem para armazenamento externo.
- **Coleções antigas:** cada mudança nos Trechos cria uma coleção nova no ChromaDB e as antigas continuam no disco. Apague a pasta `chroma_db` e recopie o índice quando o disco pesar.
