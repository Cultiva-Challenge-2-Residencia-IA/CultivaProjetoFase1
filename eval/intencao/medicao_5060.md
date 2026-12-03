# Medição da intenção na RTX 5060 (issue #129, revisão do PR #142)

Critério escrito antes de medir: [`criterios.md`](criterios.md), seção "Critério da régua". Rodar
nesta máquina, com o Ollama do systemd em `localhost:11434` preso à RTX 5060.

## Tempo estimado

- Régua `dev` (30 casos): de 10 a 25 min por execução na RTX 5060 (as execuções `base`, `nota` e
  `guardrail` levaram 10, 4 e 25 min). Quatro execuções: cerca de 1 h a 1 h 40.
- Conjunto da intenção, `dev` (51 casos, só a rota, agentes falsos): cerca de 5 min.
- Juízes (subagentes do Claude, dois por lote e um terceiro nas divergências): cerca de 10 a 15 min por
  lote, os quatro lotes em paralelo.

## 1. Preparar

```bash
cd ~/ResIA/Challenge2/CultivaProjetoFase1
git fetch origin && git switch feat/issue-129-intencao && git pull
git status --short                      # precisa estar limpo (a régua grava se havia mudança local)
uv sync
```

Registrar no resultado:

```bash
nvidia-smi --query-gpu=index,name,memory.total --format=csv
ollama --version
systemctl show ollama -p Environment    # CUDA_VISIBLE_DEVICES, OLLAMA_NUM_PARALLEL, OLLAMA_FLASH_ATTENTION...
ollama list | grep gemma4               # gemma4:e4b
git rev-parse --short HEAD
```

As variáveis do servidor ficam iguais nas quatro execuções. Na #107, `OLLAMA_NUM_PARALLEL=2` serviu para
os agentes em paralelo; se o servidor estiver com outro valor, registre e não mude no meio.

Confira que o modelo está na RTX 5060, e não na CPU. O `ollama ps` mostra o tamanho errado para o
`gemma4:e4b` (ADR 0004); use o `nvidia-smi` durante uma chamada. A própria régua confere a GPU e para
se o modelo estiver na CPU (não use `--permitir-cpu`).

## 2. Régua `dev`, intenção ligada e desligada, duas vezes cada

Intercale as configurações (ligada, desligada, ligada, desligada), para o mesmo efeito de máquina cair
nas duas:

```bash
CULTIVA_INTENCAO=true  uv run python -m src.evaluation.regua responder --split dev --rotulo intencao-ligada-1
CULTIVA_INTENCAO=false uv run python -m src.evaluation.regua responder --split dev --rotulo intencao-desligada-1
CULTIVA_INTENCAO=true  uv run python -m src.evaluation.regua responder --split dev --rotulo intencao-ligada-2
CULTIVA_INTENCAO=false uv run python -m src.evaluation.regua responder --split dev --rotulo intencao-desligada-2
```

O `responder` grava a cada resposta e retoma de onde parou se for interrompido. Não use o `test` da
régua.

## 3. Julgar às cegas (`eval/regua/criterios.md`, `eval/regua/prompt_juiz.md`)

Para cada rótulo:

```bash
uv run python -m src.evaluation.regua exportar --split dev --rotulo intencao-ligada-1
```

O comando grava o lote com nome neutro em `eval/regua/juiz/lote_<código>.json` e imprime o pedido.
No Claude Code, peça dois subagentes em paralelo por lote: "Siga eval/regua/prompt_juiz.md para o lote
<código>, como juiz j1" (e j2). Os juízes não podem saber qual configuração gerou o lote: não diga o
rótulo nem mencione a intenção. Depois:

```bash
uv run python -m src.evaluation.regua importar --split dev --rotulo intencao-ligada-1
```

Se houver divergência, o `importar` monta `juiz/<lote>_desempate.json` e imprime o pedido do juiz j3.
Rode o `importar` de novo depois do desempate e, por fim:

```bash
uv run python -m src.evaluation.regua resultado --split dev --rotulo intencao-ligada-1
```

Repita para os outros três rótulos.

## 4. Conjunto da intenção, `dev`, com o código corrigido

```bash
CULTIVA_INTENCAO=true uv run python -m src.evaluation.intencao medir --split dev --rotulo depois-revisao
uv run python -m src.evaluation.intencao resumir --split dev --rotulo depois-revisao
```

Não rode o `test`: ele já foi usado uma vez.

## 5. Registrar

Em `eval/intencao/resultados.md`, uma seção datada com a máquina e as versões do passo 1, a tabela das
quatro execuções (`responde`, `fiel`, `tom`, `nao_prescreve`, médias e ruído), o conteúdo desviado e a
ação certa do passo 4, e a decisão pelo critério. Se o critério não for cumprido, mude o padrão de
`CULTIVA_INTENCAO` para `false` em `src/config.py` e no `.env.example`, e atualize `AGENTS.md`.
