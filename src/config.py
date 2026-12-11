import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


def pasta_dos_modelos(ambiente=os.environ, casa=None) -> Path:
    """Pasta dos modelos do fastembed (e5-large e reranker, cerca de 3,3 GB; issue #196).

    O padrão do fastembed é a pasta temporária do sistema, que o macOS limpa sozinho: os arquivos dos
    modelos somem, e baixar de novo pode esbarrar no limite do Hugging Face (erro 429). Sem
    `FASTEMBED_CACHE_PATH`, o projeto usa `~/.cache/fastembed`. CI e deploy definem a variável."""
    definida = (ambiente.get("FASTEMBED_CACHE_PATH") or "").strip()
    if definida:
        return Path(definida)
    return Path(casa or Path.home()) / ".cache" / "fastembed"


# O fastembed lê a variável ao criar cada modelo: definida aqui, vale para todo o projeto.
os.environ["FASTEMBED_CACHE_PATH"] = str(pasta_dos_modelos())

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
GUIDELINES_DIR = DATA_DIR / "raw" / "guidelines"
GUIDELINES_PATH = GUIDELINES_DIR / "guia_alimentar_ms_2ed.json"
TACO_RAW_PATH = DATA_DIR / "raw" / "taco" / "taco_raw.json"
KNOWLEDGE_GRAPH_PATH = DATA_DIR / "raw" / "knowledge_graph" / "nutrition_4layer_graph.json"
BENCHMARK_QUESTIONS_PATH = DATA_DIR / "benchmark" / "eval_questions.json"
BENCHMARK_REPORT_PATH = DATA_DIR / "benchmark" / "baseline_report.json"
# Benchmark v2 (issue #13): golden set com Trecho e página esperados, dev e test separados.
GOLDEN_V2_DIR = PROJECT_ROOT / "eval" / "golden" / "v2"
BENCHMARK_V2_REPORT_PATH = DATA_DIR / "benchmark" / "benchmark_v2_report.json"

# Caminhos do Corpus Curado (Catálogo Oficial manifest.yaml e JSONLs de RAG)
CORPUS_MANIFEST_PATH = PROJECT_ROOT / "corpus" / "manifest.yaml"
# Casos do detector de risco (RF-IA03), avaliados junto com o benchmark (issue #9).
RISCO_CASOS_PATH = PROJECT_ROOT / "eval" / "risco" / "casos.json"
# "Não sei" (RF-IA01, issue #6): limiar do cosseno do Trecho mais próximo no ChromaDB.
# Depende da escala do modelo de embeddings: recalibrado para o e5-large no dev de
# eval/abstencao/casos.json em 24/11/2026 (issue #15; era 0,40 com o MiniLM). Trocar o modelo exige
# recalibrar (src/evaluation/comparacao_embeddings.py; eval/runs/comparacao_embeddings_issue15.md).
ABSTENCAO_LIMIAR_COSSENO = float(os.getenv("ABSTENCAO_LIMIAR_COSSENO", "0.845"))
ABSTENCAO_CASOS_PATH = PROJECT_ROOT / "eval" / "abstencao" / "casos.json"
RISCO_HOLDOUT_PATH = PROJECT_ROOT / "eval" / "risco" / "holdout.json"
# Camada semântica do detector de risco (issue #48): modelo do Ollama local consultado quando o
# léxico não aciona. Por decisão da equipe (20/11/2026), é o mesmo modelo da síntese (OLLAMA_MODEL,
# ADR 0004): dois modelos não cabem juntos numa GPU de 8 GB, e a troca a cada pergunta estouraria o
# limite de tempo. Medição em eval/risco/llm_resultados.md. Vazio desliga a camada. Só roda com o
# Ollama habilitado (enable_ollama), então o benchmark e o CI, sem LLM, medem só o léxico. Sem teto de
# tempo (issue #128): espera enquanto o modelo gera; se o Ollama falhar ou parar de responder
# (OLLAMA_INATIVIDADE), vale só o léxico. O RNF29 (p95 <= 3 s) é medido, não imposto.
RISCO_LLM_MODELO = os.getenv("RISCO_LLM_MODELO", os.getenv("OLLAMA_MODEL", "gemma4:e4b"))
# Nível de preocupação (0 a 10) a partir do qual a camada LLM aciona. Era 1 (decisão de 17/11); passou a 3
# em 08/12/2026 (issue #201, adendo 5 de eval/risco/llm_criterios.md): com o 1, mensagens curtas de
# conversa ("Tá bom, chega") recebiam o acolhimento de crise. No 3, o recall medido continua 100%, sem
# margem: há positivos com nível exatamente 3 (eval/risco/llm_resultados.md).
RISCO_LLM_LIMIAR = int(os.getenv("RISCO_LLM_LIMIAR", "3"))
# Sinal de alerta na camada LLM do risco (issue #143): a mesma chamada reconhece também o sintoma
# físico agudo; a ordem é léxico de risco, camada LLM e léxico de alerta. Critérios em eval/alerta/criterios.md.
# Ligada desde 10/12/2026 por decisão do mantenedor (eval/alerta/resultados.md, quarta rodada): alerta
# de 3/18 para 17/18, todo alerta com a linha do CVV, e p95 de 2,3 s na máquina de referência.
ALERTA_LLM = os.getenv("CULTIVA_ALERTA_LLM", "true").strip().lower() in {"1", "true", "yes", "sim"}
# Nível mínimo (0 a 10) para a categoria `sinal_de_alerta` acionar. No dev de eval/alerta/, os alertas
# vieram de 5 a 9 e os alarmes falsos com 3 (eval/alerta/resultados.md).
ALERTA_LLM_LIMIAR = int(os.getenv("CULTIVA_ALERTA_LLM_LIMIAR", "4"))
CORPUS_RAG_DIR = PROJECT_ROOT / "corpus" / "nutricao" / "rag"
# Trechos do Agente de Saúde Física (issue #99).
CORPUS_RAG_DIR_SAUDE_FISICA = PROJECT_ROOT / "corpus" / "saudefisica" / "rag"
# Trechos do Agente de Estudos (Etapa 1).
CORPUS_RAG_DIR_ESTUDOS = PROJECT_ROOT / "corpus" / "estudos" / "rag"
TRACEABILITY_DB_PATH = Path(os.getenv("CULTIVA_TRACEABILITY_DB", str(DATA_DIR / "traceability.sqlite3")))
# Histórico das Conversas (issue #99): SQLite local, ignorado pelo Git, e quantas mensagens de cada
# chat vão ao LLM (janela).
HISTORICO_DB_PATH = Path(os.getenv("CULTIVA_HISTORICO_DB", str(DATA_DIR / "conversas.sqlite3")))
# Janela do Histórico (issue #112, ADR 0005): orçamento de tokens (proposta: 2.500) e, no máximo,
# CULTIVA_JANELA_HISTORICO mensagens (20). As respostas do assistente entram encurtadas.
JANELA_HISTORICO = int(os.getenv("CULTIVA_JANELA_HISTORICO", "20"))
ORCAMENTO_HISTORICO_TOKENS = int(os.getenv("CULTIVA_HISTORICO_TOKENS", "2500"))
# Com o modelo externo escolhido no App, a janela do modelo é muito maior que a do local (OLLAMA_NUM_CTX).
JANELA_HISTORICO_EXTERNO = int(os.getenv("CULTIVA_JANELA_HISTORICO_EXTERNO", "40"))
ORCAMENTO_HISTORICO_TOKENS_EXTERNO = int(os.getenv("CULTIVA_HISTORICO_TOKENS_EXTERNO", "8000"))
# Fatos do Usuário (issue #112): a memória fica desligada até o Usuário aceitar (opt-in). Sem App, o
# aceite vem da API; CULTIVA_MEMORIA_PADRAO vale para quem ainda não respondeu, só em testes e uso
# local com dados sintéticos: "desligada" (padrão), "ligada" ou "ligada_com_saude".
MEMORIA_PADRAO = os.getenv("CULTIVA_MEMORIA_PADRAO", "desligada").strip().lower()
# Fato sem atualização deixa de valer depois deste prazo (proposta).
FATOS_PRAZO_DIAS = int(os.getenv("CULTIVA_FATOS_PRAZO_DIAS", "90"))
# Salvaguarda da issue #214: todo fato de restrição, intolerância ou alergia alimentar vai à Subpergunta
# de Nutrição, sem depender da escolha do LLM. Desligada: muda a regra do ADR 0005 (o LLM escolhe por
# Subpergunta, RF-IA09), e ligá-la é decisão do grupo (eval/projetor/criterios.md, nota de 09/12/2026).
FATOS_RESTRICAO_SEMPRE_NUTRICAO = os.getenv(
    "CULTIVA_FATOS_RESTRICAO_SEMPRE_NUTRICAO", "false").strip().lower() in {"1", "true", "sim", "yes"}
# Quem escolhe os Fatos do Usuário de cada Subpergunta (issue #225; eval/projetor/criterios.md): "reescrita"
# (padrão, a chamada da reescrita com a instrução da #214), "reescrita_v2" (a mesma chamada, com o critério
# do fato que mudaria a resposta) ou "chamada" (uma chamada curta por Subpergunta, só para os fatos).
FATOS_ESCOLHA = os.getenv("CULTIVA_FATOS_ESCOLHA", "reescrita").strip().lower()
if FATOS_ESCOLHA not in ("reescrita", "reescrita_v2", "chamada"):
    raise ValueError(f"CULTIVA_FATOS_ESCOLHA deve ser reescrita, reescrita_v2 ou chamada, e veio {FATOS_ESCOLHA!r}")
# Limites do Contexto do App recebido no /chat (issue #179, adendo ao ADR 0005).
CONTEXTO_MAX_TEXTO = int(os.getenv("CULTIVA_CONTEXTO_MAX_TEXTO", "200"))
CONTEXTO_MAX_ITENS = int(os.getenv("CULTIVA_CONTEXTO_MAX_ITENS", "20"))
# Compromissos dos próximos 30 dias que o App envia para o planejamento (agenda do mês).
CONTEXTO_MAX_AGENDA = int(os.getenv("CULTIVA_CONTEXTO_MAX_AGENDA", "60"))

# Áudio (issue #155): modelo do faster-whisper local, na CPU. "medium" escolhido no dev do CORAA (eval/multimodal/criterios_audio.md).
AUDIO_MODELO = os.getenv("CULTIVA_AUDIO_MODELO", "medium").strip() or "medium"

# Limites do Resumo semanal (issue #181, adendo ao ADR 0005).
RESUMO_MIN_DIAS_PADRAO = int(os.getenv("CULTIVA_RESUMO_MIN_DIAS", "3"))
RESUMO_MAX_SUGESTOES = int(os.getenv("CULTIVA_RESUMO_MAX_SUGESTOES", "3"))
RESUMO_MAX_TEXTO = int(os.getenv("CULTIVA_RESUMO_MAX_TEXTO", "200"))
RESUMO_MAX_DIAS = int(os.getenv("CULTIVA_RESUMO_MAX_DIAS", "7"))
# Guardrail de prescrição (issue #39): camada LLM local consultada quando as regras não acionam.
# Sem Ollama (CI, benchmark), só as regras. Qualquer falha ou tempo esgotado faz valer só as regras.
# Respostas mais humanas (issue #104): redação final a partir das frases checadas, com o LLM local.
# Ligada por padrão: no test, cumpriu utilidade e exagero (eval/redacao/resultados.md).
REDACAO_LLM = os.getenv("CULTIVA_REDACAO", "true").strip().lower() in {"1", "true", "sim", "yes"}
# Aviso de "sem resposta direta" na redação (issue #203): o redator diz se as frases respondem à pergunta e,
# se não, a resposta começa por um aviso fixo. No test da régua não cumpriu as regras (responde 21 -> 20,
# tom 28 -> 26; eval/redacao/resultados.md); ligado por decisão do mantenedor em 08/12/2026.
REDACAO_AVISO_SEM_RESPOSTA = os.getenv("CULTIVA_REDACAO_AVISO_SEM_RESPOSTA", "true").strip().lower() in {
    "1", "true", "sim", "yes"}
PRESCRICAO_LLM = os.getenv("CULTIVA_PRESCRICAO_LLM", "true").strip().lower() in {"1", "true", "sim", "yes"}
# Autenticação dos endpoints de chat e de exclusão (issue #108, src/chat/autenticacao.py). O segredo
# (CULTIVA_AUTH_SEGREDO) e a flag de desenvolvimento (CULTIVA_AUTH_DESLIGADA) são lidos a cada pedido,
# não aqui; esta é só a validade dos tokens de teste emitidos pela linha de comando.
AUTH_VALIDADE_PADRAO_S = int(os.getenv("CULTIVA_AUTH_VALIDADE_S", "3600"))
# Pedidos por minuto por Usuário nos POST de chat e de multimodal (0 desliga). Em memória, 1 worker.
LIMITE_POR_MINUTO = int(os.getenv("CULTIVA_LIMITE_POR_MINUTO", "6"))
# Origens CORS da versão web do app, separadas por vírgula. Vazio: sem CORS.
CORS_ORIGENS = [o.strip() for o in os.getenv("CULTIVA_CORS_ORIGENS", "").split(",") if o.strip()]
# Reescrita de consulta com o LLM local (issue #99): pergunta de continuação e área das mensagens sem
# termo. Ligada por padrão.
REESCRITA_LLM = os.getenv("CULTIVA_REESCRITA_LLM", "true").strip().lower() in {"1", "true", "sim", "yes"}
# Intenção da mensagem na mesma chamada da reescrita (issue #129): com ela, o LLM decide a rota e as
# regras ficam de reserva (sem LLM ou saída inválida) e de salvaguarda (termo das duas áreas aciona as
# duas). Critérios em eval/intencao/criterios.md.
INTENCAO_LLM = os.getenv("CULTIVA_INTENCAO", "true").strip().lower() in {"1", "true", "sim", "yes"}
# Ações propostas na resposta do chat (issue #180; src/orquestrador/acoes.py): tarefa, água e refeição,
# que o App grava só depois da confirmação. Ligadas desde 10/12/2026 pela regra do segundo ciclo: no test2,
# tipo 1,00, argumentos 0,92 e nenhuma ação indevida (eval/acoes/resultados.md). Com a chave, a reescrita
# também marca o pedido de registro.
ACOES_PROPOSTAS = os.getenv("CULTIVA_ACOES_PROPOSTAS", "true").strip().lower() in {"1", "true", "sim", "yes"}
# Regras por código do PR #251 (testes manuais de 10/12/2026), ligadas por padrão como entraram e ainda sem
# medição num conjunto; as chaves existem para medir cada uma desligada na régua grande (#229).
# Relato de refeição sem plano no pedido troca a resposta pela explicação do que falta para registrar.
FALTA_O_PLANO_NO_RELATO = os.getenv("CULTIVA_FALTA_O_PLANO_NO_RELATO", "true").strip().lower() in {"1", "true", "sim", "yes"}
# Reescrita sem nenhum radical da mensagem é descartada, e vale a frase da pessoa.
REESCRITA_DESCARTA_TROCADA = os.getenv("CULTIVA_REESCRITA_DESCARTA_TROCADA", "true").strip().lower() in {"1", "true", "sim", "yes"}
# Sem base na pergunta reescrita, o agente tenta uma vez a frase da pessoa antes do "não sei".
SEGUNDA_BUSCA_ANTES_DO_NAO_SEI = os.getenv("CULTIVA_SEGUNDA_BUSCA_ANTES_DO_NAO_SEI", "true").strip().lower() in {"1", "true", "sim", "yes"}
# Trecho hipotético (HyDE) e pergunta completa como consultas extras na busca. Desligado por padrão
# pela regra registrada antes da medição: no dev, melhorou o MRR de Saúde Física (+0,161) e piorou o
# de Nutrição (-0,069) (eval/multiagentes/resultados.md).
HYDE_NA_BUSCA = os.getenv("CULTIVA_HYDE_NA_BUSCA", "false").strip().lower() in {"1", "true", "sim", "yes"}
# Agentes de área em paralelo no Chat geral com duas áreas (issue #107). Ligado pela regra registrada
# antes da medição (eval/multiagentes/latencia_criterios.md): no dev, o p95 de duas áreas caiu de 43,3
# para 33,9 s. O ganho depende de o Ollama atender duas requisições ao mesmo tempo
# (OLLAMA_NUM_PARALLEL=2 no servidor); sem isso, ele enfileira e o tempo fica como em sequência.
AGENTES_EM_PARALELO = os.getenv("CULTIVA_AGENTES_EM_PARALELO", "true").strip().lower() in {"1", "true", "sim", "yes"}

# Gate de aprovação (ADR 0002, issue #7): por padrão só fontes com approval_status
# "aprovado" entram no índice. A flag de desenvolvimento inclui também as "pendente".
INCLUDE_PENDING_SOURCES = os.getenv("CULTIVA_INCLUIR_PENDENTES", "false").strip().lower() in (
    "1",
    "true",
    "sim",
    "yes",
)

# Configurações do Banco Vetorial Persistente (ChromaDB) e Modelo de Embeddings
VECTOR_STORE_DIR = DATA_DIR / "vector_store" / "chroma_db"
VECTOR_COLLECTION_NAME = os.getenv(
    "VECTOR_COLLECTION_NAME", "cultiva_nutricao_evidencias"
)
# Modelo local do fastembed (ADR 0006, issue #15). Escolhido na comparação com o MiniLM-L12 e o
# mpnet multilíngues: eval/runs/comparacao_embeddings_issue15.md. Trocar o modelo muda a escala do
# cosseno: recalibre ABSTENCAO_LIMIAR_COSSENO junto.
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "intfloat/multilingual-e5-large")
# Com "true" (padrão), o texto vai ao modelo de embeddings em minúsculas e sem acentos, como no
# BM25. A dimensão dos vetores vem do próprio modelo (catálogo do fastembed).
EMBEDDING_NORMALIZAR_TEXTO = os.getenv("EMBEDDING_NORMALIZAR_TEXTO", "true").strip().lower() in {
    "1", "true", "sim", "yes"
}
# Cache dos vetores dos Trechos, por modelo e texto (issue #15): só Trechos novos ou alterados são
# recalculados ao refazer uma coleção. Vazio desliga o cache.
_cache_vetores = os.getenv("EMBEDDING_CACHE_PATH", str(DATA_DIR / "vector_store" / "vetores_cache.sqlite3")).strip()
EMBEDDING_CACHE_PATH = Path(_cache_vetores) if _cache_vetores else None
# Textos por chamada ao modelo de embeddings. O padrão do fastembed (256) faz o e5-large passar de
# 12 GB de memória num lote de Trechos longos (512 tokens): o runner do CI, com 16 GB, para de
# responder e é derrubado. Com 16, o pico fica perto de 2 GB, sem perda de velocidade em CPU.
EMBEDDING_LOTE_MODELO = int(os.getenv("EMBEDDING_LOTE_MODELO", "16"))
# Embeddings na GPU (opt-in, uso local): exige o onnxruntime-gpu no lugar do onnxruntime, com as
# bibliotecas CUDA e cuDNN (pacotes nvidia-* do pip). O CI e o padrão seguem em CPU.
EMBEDDINGS_GPU = os.getenv("CULTIVA_EMBEDDINGS_GPU", "false").strip().lower() in {"1", "true", "sim", "yes"}
# Placa dos embeddings, na ordem do CUDA (a mais rápida primeiro). O e5-large ocupa cerca de 3 GB: numa
# máquina com duas placas, deixe o gemma do Ollama sozinho na maior e os embeddings na outra.
EMBEDDINGS_GPU_ID = int(os.getenv("CULTIVA_EMBEDDINGS_GPU_ID", "0"))
# O reranker pode ir à GPU sem os embeddings, quando a memória da placa é dividida com o Ollama.
RERANKER_GPU = os.getenv("CULTIVA_RERANKER_GPU", str(EMBEDDINGS_GPU)).strip().lower() in {"1", "true", "sim", "yes"}
# Parâmetros do índice HNSW do ChromaDB. Com os padrões, a busca aproximada perdia vizinhos
# e variava a cada carga do índice; com `ef_search` 200, o top-24 coincidia com a busca exata no corpus de
# Nutrição e Saúde Física, mas com os 673 Trechos de Estudos (3.027 aprovados) o recall caiu a 98,7% no CI
# (a construção do índice é multithread, então varia a cada vez). Com 400, 6 de 6 construções com 4 CPUs
# acertaram 384 de 384 vizinhos, e a busca leva o mesmo tempo (o custo é o embedding da pergunta).
HNSW_EF_CONSTRUCTION = int(os.getenv("HNSW_EF_CONSTRUCTION", "200"))
HNSW_EF_SEARCH = int(os.getenv("HNSW_EF_SEARCH", "400"))

# Envio externo: só ao DeepSeek, e só quando a pessoa escolhe (ADR 0003).
ALLOW_EXTERNAL_LLM = os.getenv("ALLOW_EXTERNAL_LLM", "false").strip().lower() in (
    "1",
    "true",
    "sim",
    "yes",
)

# Único provedor externo (adendo ao ADR 0003): o modelo que a pessoa escolhe no App (`modelo: "externo"`) e a visão
# da importação de documentos (`permitir_deepseek`). Sem a chave, nada sai. Não há reserva automática.
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
DEEPSEEK_TIMEOUT = float(os.getenv("DEEPSEEK_TIMEOUT", "90.0"))

# Configurações do Modelo Local (Ollama - Fallback Opcional)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
# Modelo principal e reserva escolhidos por medição na issue #55 (ADR 0004).
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma4:e4b")
OLLAMA_FALLBACK_MODEL = os.getenv("OLLAMA_FALLBACK_MODEL", "qwen2.5:7b")
# Condições da medição do ADR 0004: contexto de 8192 tokens e modo de raciocínio desligado (modelos
# que raciocinam por padrão, como o qwen3.5, multiplicam a latência). A saída vai até 2048 tokens:
# com 1024, o gemma4:e4b truncava o JSON da citação por frase (issue #12) em 3 de 30 casos do dev.
OLLAMA_NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))
OLLAMA_NUM_PREDICT = int(os.getenv("OLLAMA_NUM_PREDICT", "2048"))
OLLAMA_THINK = os.getenv("OLLAMA_THINK", "false").strip().lower() in {"1", "true", "sim", "yes"}
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
# Chamadas ao Ollama com streaming e sem teto de tempo total (issue #128, src/agent/ollama_stream.py).
# Antes, cada etapa tinha um teto (síntese 180 s, reescrita 30 s, prescrição 8 s, risco 3 s): numa
# GPU de 4 GB (GTX 1650), o gemma4:e4b não cabe inteiro, a reescrita levava cerca de 40 s, e as
# etapas caíam na reserva (regras, léxico, síntese extrativa) sem nenhum aviso. Agora a chamada só
# desiste quando o Ollama fica OLLAMA_INATIVIDADE segundos sem mandar nenhum pedaço (o primeiro sai
# depois da carga do modelo e da leitura do prompt) ou quando a conexão não abre em OLLAMA_CONEXAO.
OLLAMA_INATIVIDADE = float(os.getenv("OLLAMA_INATIVIDADE", "120.0"))
OLLAMA_CONEXAO = float(os.getenv("OLLAMA_CONEXAO", "5.0"))
# Amostragem das chamadas do chat ao LLM (síntese, reescrita e intenção, redator, conversa social,
# Sincronizador, camada LLM da prescrição e reformulação). O produto usa 0,1 sem semente. A régua mede
# com temperatura 0 e semente fixa (issue #136, `regua responder --temperatura 0 --semente 136`), que
# troca estes valores em tempo de execução: leia-os por `amostragem_llm()`, e não por import direto.
def temperatura_do_ambiente(ambiente=os.environ) -> float:
    """Temperatura das chamadas do chat ao LLM; o produto usa 0,1 (issue #136)."""
    return float(ambiente.get("CULTIVA_LLM_TEMPERATURA") or "0.1")


def semente_do_ambiente(ambiente=os.environ) -> "int | None":
    """Semente das chamadas do chat ao LLM; o produto não fixa semente (issue #136)."""
    valor = ambiente.get("CULTIVA_LLM_SEMENTE")
    return int(valor) if valor else None


LLM_TEMPERATURA = temperatura_do_ambiente()
LLM_SEMENTE = semente_do_ambiente()


def amostragem_llm() -> dict:
    """Opções de amostragem do Ollama: a temperatura e, se definida, a semente."""
    opcoes: dict = {"temperature": LLM_TEMPERATURA}
    if LLM_SEMENTE is not None:
        opcoes["seed"] = LLM_SEMENTE
    return opcoes


# Parâmetros do Motor RAG Híbrido (Fase 1 Baseline)
TOP_K_BM25 = int(os.getenv("TOP_K_BM25", "8"))
TOP_K_VECTOR = int(os.getenv("TOP_K_VECTOR", "8"))
RRF_K = int(os.getenv("RRF_K", "60"))
WEIGHT_BM25 = float(os.getenv("WEIGHT_BM25", "0.55"))
WEIGHT_VECTOR = float(os.getenv("WEIGHT_VECTOR", "0.45"))
TOP_K_FINAL = int(os.getenv("TOP_K_FINAL", "4"))
MAX_CHUNKS_PER_DOC = int(os.getenv("MAX_CHUNKS_PER_DOC", "2"))

# Ranking (issue #35). A ablação mostrou que a sobreposição de termos (0,25) e o bônus de
# evidência pesavam cerca de 10 vezes a fusão RRF e decidiam o ranking sozinhos; a mistura
# densa com TF-IDF/LSA também não ajudava. Padrão: RRF puro sobre BM25 + ChromaDB.
# Detalhes e números: eval/runs/ablacao_mrr_issue35.md.
# MODO_DENSO: "chromadb_pure" (só ChromaDB), "chromadb_dense" (ChromaDB + TF-IDF/LSA) ou "legacy_lsa".
MODO_DENSO = os.getenv("MODO_DENSO", "chromadb_pure")
RERANK_PESO_SOBREPOSICAO = float(os.getenv("RERANK_PESO_SOBREPOSICAO", "0.0"))
RERANK_BONUS_EVIDENCIA = os.getenv("RERANK_BONUS_EVIDENCIA", "false").strip().lower() in {"1", "true", "sim"}


def _ligado(nome: str, padrao: str) -> bool:
    return os.getenv(nome, padrao).strip().lower() in {"1", "true", "sim", "yes"}


# Registro de lacunas do corpus (issue #106): cada "não sei" de Agente de área vira uma linha no SQLite
# do Histórico, com a pergunta mascarada (src/chat/lacunas.py).
REGISTRO_LACUNAS = _ligado("CULTIVA_REGISTRO_LACUNAS", "true")


# Relevância da busca (issue #105; critérios e medição em eval/relevancia/). Reranker cross-encoder
# multilíngue, local pelo fastembed, sobre os RERANKER_CANDIDATOS primeiros da busca híbrida, ligado
# por área. No dev com o e5-large (#15): em Saúde Física, MRR da fonte de 0,300 para 0,667 (jina) e
# 0,600 (bge). Em Nutrição, o recall@4 tinha caído de 0,602 para 0,579, mas a queda era de Trechos não
# julgados contados como irrelevantes; com o pool completo do golden v2 (03/12/2026), o reranker melhora
# recall, nDCG e MRR no dev, e fica ligado também em Nutrição (eval/relevancia/resultados.md, seção 9).
# Licença do jina: CC BY-NC 4.0 (pesquisa e avaliação; projeto acadêmico). O bge-reranker-v2-m3 é
# Apache-2.0 e cerca de 2,7 vezes mais lento.
RERANKER_MODELO = os.getenv("RERANKER_MODELO", "jinaai/jina-reranker-v2-base-multilingual")
RERANKER_CANDIDATOS = int(os.getenv("RERANKER_CANDIDATOS", "20"))
RERANKER_NUTRICAO = _ligado("CULTIVA_RERANKER_NUTRICAO", "true")
RERANKER_SAUDE_FISICA = _ligado("CULTIVA_RERANKER_SAUDE_FISICA", "true")
RERANKER_ESTUDOS = _ligado("CULTIVA_RERANKER_ESTUDOS", "false")
# Cache em disco das notas do reranker, por modelo, pergunta e texto do Trecho (CacheDeNotas em
# src/retrieval/reranker_cruzado.py). Vazio (padrão) desliga: o produto não grava nada derivado das
# perguntas dos usuários. O CI liga no job de avaliação, que repete as mesmas perguntas do golden set.
_cache_notas = os.getenv("RERANKER_CACHE_PATH", "").strip()
RERANKER_CACHE_PATH = Path(_cache_notas) if _cache_notas else None
# Filtro de relevância antes da síntese, por área: Trecho com nota do cross-encoder abaixo do limiar
# não vai para a síntese; sem nenhum, a resposta é a lacuna explícita (src/rag/relevancia.py). Limiar
# calibrado no dev das duas áreas juntas (lacuna indevida <= 5%; 0,146 com o MiniLM, 0,145 com o
# e5-large). Desligado por padrão nas duas áreas (revisão do PR da #105, 26/11/2026): em Saúde Física,
# a lacuna indevida foi de 0,17 no test com o MiniLM e de 0,10 no dev com o e5-large (critério 0,05);
# em Nutrição, derrubava o gate v1 com o MiniLM. Volta num novo ciclo, com casos novos.
FILTRO_RELEVANCIA_NUTRICAO = _ligado("CULTIVA_FILTRO_RELEVANCIA_NUTRICAO", "false")
# Issue #118: ligado em Saúde Física, com o limiar calibrado no dev da régua de perguntas reais
# (eval/regua/calibracao_dev_guardrail.json: "não sei" em 2 de 2 sem cobertura e 1 de 11 indevido).
# Em Nutrição, o cross-encoder não separou cobertos de sem cobertura (1 de 6) e o filtro segue desligado.
FILTRO_RELEVANCIA_SAUDE_FISICA = _ligado("CULTIVA_FILTRO_RELEVANCIA_SAUDE_FISICA", "true")
FILTRO_RELEVANCIA_ESTUDOS = _ligado("CULTIVA_FILTRO_RELEVANCIA_ESTUDOS", "false")
# Filtro de população do Trecho em Nutrição (issue #202): Trecho de gestação, diabetes etc. só vai à síntese
# quando a pergunta ou os Fatos do Usuário citam essa população. Critérios em eval/populacao/criterios.md.
FILTRO_POPULACAO_NUTRICAO = _ligado("CULTIVA_FILTRO_POPULACAO_NUTRICAO", "false")
FILTRO_RELEVANCIA_LIMIAR = float(os.getenv("FILTRO_RELEVANCIA_LIMIAR", "0.146"))
# Limiar por área (issue #118): a escala do cross-encoder muda com o idioma das fontes (português em
# Nutrição, inglês em Saúde Física). Sem o valor da área, vale o FILTRO_RELEVANCIA_LIMIAR.
FILTRO_RELEVANCIA_LIMIAR_NUTRICAO = float(os.getenv("FILTRO_RELEVANCIA_LIMIAR_NUTRICAO", str(FILTRO_RELEVANCIA_LIMIAR)))
FILTRO_RELEVANCIA_LIMIAR_SAUDE_FISICA = float(
    os.getenv("FILTRO_RELEVANCIA_LIMIAR_SAUDE_FISICA", "0.0878"))
FILTRO_RELEVANCIA_LIMIAR_ESTUDOS = float(os.getenv("FILTRO_RELEVANCIA_LIMIAR_ESTUDOS", str(FILTRO_RELEVANCIA_LIMIAR)))
# Reformulação pelo LLM quando nenhum Trecho passa (só age com o filtro de relevância da área ligado). No dev
# da #105 tirou da lacuna também casos sem base (0,714 para 0,643). Ligada desde 11/12/2026 por decisão do
# mantenedor (eval/comparacao_modelos/).
REFORMULACAO_LLM = _ligado("CULTIVA_REFORMULACAO_LLM", "true")
# Avaliador de evidência antes da síntese (issue #130, src/rag/avaliador_evidencia.py): o LLM local diz
# quais Trechos respondem à pergunta; sem nenhum, a resposta é a lacuna explícita. Ligado nas duas áreas
# desde 11/12/2026 por decisão do mantenedor (eval/comparacao_modelos/).
AVALIADOR_EVIDENCIA_NUTRICAO = _ligado("CULTIVA_AVALIADOR_EVIDENCIA_NUTRICAO", "true")
AVALIADOR_EVIDENCIA_SAUDE_FISICA = _ligado("CULTIVA_AVALIADOR_EVIDENCIA_SAUDE_FISICA", "true")
# Versão do prompt do avaliador (v1, v2 ou v3; ver src/rag/avaliador_evidencia.py).
AVALIADOR_EVIDENCIA_VERSAO = os.getenv("CULTIVA_AVALIADOR_EVIDENCIA_VERSAO", "v1").strip().lower()
if AVALIADOR_EVIDENCIA_VERSAO not in ("v1", "v2", "v3"):
    raise ValueError(f"CULTIVA_AVALIADOR_EVIDENCIA_VERSAO deve ser v1, v2 ou v3, e veio {AVALIADOR_EVIDENCIA_VERSAO!r}")
# Versão do prompt da síntese de Nutrição e de Saúde Física (issue #134, eval/prompt_v6/criterios.md):
# v4 (#67) ou v6 (resposta direta à pergunta primeiro, com exemplos). v6 desde 11/12/2026 por decisão do
# mantenedor (eval/comparacao_modelos/); os exemplos dele ainda falam em "os trechos" (#220).
PROMPT_SINTESE = os.getenv("CULTIVA_PROMPT_SINTESE", "v6").strip().lower()
if PROMPT_SINTESE not in ("v4", "v6"):
    raise ValueError(f"CULTIVA_PROMPT_SINTESE deve ser v4 ou v6, e veio {PROMPT_SINTESE!r}")
# Trecho hipotético (HyDE) na busca só do Agente de Saúde Física (CULTIVA_HYDE_NA_BUSCA vale para as
# duas). Desligado pela regra do dev: com o e5-large, MRR da fonte +0,037 (a regra pede +0,05), e as
# duas consultas extras levam o agente de cerca de 1,3 s para 4,2 s. Com o MiniLM: +0,075 no dev, −0,042 no test.
HYDE_NA_BUSCA_SAUDE_FISICA = _ligado("CULTIVA_HYDE_NA_BUSCA_SAUDE_FISICA", "false")
# Subpergunta da reescrita como consulta extra na busca, por área (issue #138): na pergunta de uma área
# só, sem Histórico, a busca usa a frase da pessoa e, quando a reescrita a escreveu de outro jeito,
# também a Subpergunta, fundidas por RRF. Desligada nas duas áreas pela regra do dev (03/12/2026,
# eval/relevancia/resultados.md, seção 7): em Nutrição, recall@4 0,602 → 0,472; em Saúde Física, MRR da
# fonte +0,011 (a regra pede +0,05), com a busca de cerca de 1,3 s para 2,8 s.
SUBPERGUNTA_NA_BUSCA_NUTRICAO = _ligado("CULTIVA_SUBPERGUNTA_NA_BUSCA_NUTRICAO", "false")
SUBPERGUNTA_NA_BUSCA_SAUDE_FISICA = _ligado("CULTIVA_SUBPERGUNTA_NA_BUSCA_SAUDE_FISICA", "false")
SUBPERGUNTA_NA_BUSCA_ESTUDOS = _ligado("CULTIVA_SUBPERGUNTA_NA_BUSCA_ESTUDOS", "false")
# Consulta em inglês na busca de Saúde Física (issue #222): a 1ª consulta de `reformular`, com os termos
# técnicos em inglês, entra como consulta extra (RRF) em toda pergunta de Saúde Física. Ligada desde
# 11/12/2026 por decisão do mantenedor, apesar da regra da confirmação (eval/consulta_ingles/resultados.md): `funciona` +9 p.p., mas o "não sei" correto
# caiu de 25 para 18, porque o filtro, calibrado sem ela, deixa passar Trechos em temas sem cobertura.
CONSULTA_INGLES_SAUDE_FISICA = _ligado("CULTIVA_CONSULTA_INGLES_SAUDE_FISICA", "true")
# Glossário de academia na consulta do Agente de Saúde Física (issue #138, camada 1;
# src/retrieval/glossario_academia.py): acrescenta os termos das fontes em inglês à pergunta. Ligado por
# decisão do mantenedor em 10/12/2026 (eval/relevancia/resultados.md, seção 10): sem LLM, cerca de 0,1 ms,
# controles idênticos com o gabarito revisado, 1 piora na gíria nova e +0,12 de acerto na gíria antiga.
GLOSSARIO_ACADEMIA = _ligado("CULTIVA_GLOSSARIO_ACADEMIA", "true")
# Com o glossário ligado, o filtro de relevância de Saúde Física também julga a consulta expandida
# (eval/relevancia/criterios.md, seção 8). Ligado desde 11/12/2026 por decisão do mantenedor.
GLOSSARIO_NO_FILTRO = _ligado("CULTIVA_GLOSSARIO_NO_FILTRO", "true")

# Observabilidade (proposta técnica, ainda não documentada na Documentacao-Cultiva; ADR 0003).
# Desligada por padrão: só envia traces ao Langfuse com CULTIVA_LANGFUSE=true e as chaves
# LANGFUSE_PUBLIC_KEY e LANGFUSE_SECRET_KEY definidas. O destino padrão é um Langfuse local
# (LANGFUSE_BASE_URL=http://localhost:3000), e não a nuvem, que é o padrão do SDK: servidor fora
# desta máquina, inclusive auto-hospedado pela equipe, exige ALLOW_EXTERNAL_LANGFUSE=true, como o
# ALLOW_EXTERNAL_LLM faz para o DeepSeek. Sem essa liberação, o Langfuse fica desligado.
LANGFUSE_BASE_URL = (
    os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_HOST") or "http://localhost:3000"
).strip()
ALLOW_EXTERNAL_LANGFUSE = os.getenv("ALLOW_EXTERNAL_LANGFUSE", "false").strip().lower() in {
    "1", "true", "sim", "yes"
}
# Versão do código registrada em cada trace (campo "release" do Langfuse). Sem a variável, usa o
# commit atual do Git, para comparar traces de antes e depois de um merge.
LANGFUSE_RELEASE = os.getenv("LANGFUSE_RELEASE", "").strip()
# Texto das conversas do chat nos traces (ADR 0003, decisão 8). "consentimento" (padrão): os traces levam só
# metadados, e o texto mascarado só entra nos pedidos em que o Usuário ligou o compartilhamento no app;
# "sempre": sempre (desenvolvimento local, dados sintéticos); "nunca": nunca.
LANGFUSE_TEXTO_DO_CHAT = os.getenv("LANGFUSE_TEXTO_DO_CHAT", "consentimento").strip().lower()


def destino_local(url: str) -> bool:
    """O endereço aponta para esta máquina (loopback)?"""
    from urllib.parse import urlparse

    return (urlparse(url).hostname or "").lower() in {"localhost", "127.0.0.1", "::1"}


LANGFUSE_PEDIDO = (
    os.getenv("CULTIVA_LANGFUSE", "false").strip().lower() in {"1", "true", "sim", "yes"}
    and bool(os.getenv("LANGFUSE_PUBLIC_KEY", "").strip())
    and bool(os.getenv("LANGFUSE_SECRET_KEY", "").strip())
)


def langfuse_liberado(pedido: bool, url: str, permitir_externo: bool) -> bool:
    """Liga o Langfuse só se foi pedido e o destino é local ou o envio externo foi liberado."""
    return pedido and (destino_local(url) or permitir_externo)


LANGFUSE_ATIVO = langfuse_liberado(LANGFUSE_PEDIDO, LANGFUSE_BASE_URL, ALLOW_EXTERNAL_LANGFUSE)
