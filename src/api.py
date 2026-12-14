import sys
import threading
import time
from typing import Literal, Optional
from typing import List

from fastapi.middleware.cors import CORSMiddleware
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from src.agent.consultant_baseline import NutritionConsultantBaseline
from src.rag.corpus_loader import inventario_de_fontes
from fastapi.responses import JSONResponse
from src.agent.estado_ollama import ollama_no_ar_em_cache
from src.agent.llm_client import IaIndisponivel
from src.agent.deepseek import ClienteJsonDeepSeek, modelo_externo_escolhivel
from src.agent.llm_json import ClienteJsonOllama
from src.multimodal.pdf import extrair_paginas
from src.multimodal.plano_alimentar import IaLocalIndisponivel, PlanoInvalido, estruturar as estruturar_plano
from src.multimodal.transcricao import transcrever, visao_externa, visao_ollama
from src.config import DEEPSEEK_MODEL, OLLAMA_BASE_URL, OLLAMA_FALLBACK_MODEL, OLLAMA_MODEL
from src.config import CORS_ORIGENS, LIMITE_POR_MINUTO, TOP_K_FINAL
from src.models.schemas import ConsultantResponse
from src.agent.traceability import register_incorrect_feedback, save_response_trace
from src.observabilidade import registrar_feedback_incorreto
from src.chat.autenticacao import (
    AutenticacaoNaoConfigurada,
    TokenInvalido,
    configuracao_do_ambiente,
    verificar_token,
)
from src.chat.jwt_supabase import JwksIndisponivel, verificador_do_ambiente
from src.chat.servico import CHATS, ConversaDeOutroUsuario, MemoriaNaoConsentida, RespostaDoChat, ServicoDeChat
from src.orquestrador.contexto_app import ContextoDoApp
from src.orquestrador.fatos import fato_seguro
from src.orquestrador.resumo_semanal import PedidoResumoSemanal, RespostaResumoSemanal, gerar_resumo_semanal
from src.multimodal.imagem import (MAX_BYTES_IMAGEM, MAX_FOTOS, ImagemInvalida, ler_rotulo, perguntar_fotos,
                                   resumir_fotos)
from src.multimodal import audio as _audio
from src.multimodal.pdf import MAX_BYTES, PDFInvalido, perguntar_pdf, resumir_pdf
from src.operacao.acesso import RegistroDeAcesso

app = FastAPI(
    title="Consultor Científico de Nutrição Baseado em Evidências (Fase 1 - Baseline RAG Híbrido)",
    description=(
        "Sistema de apoio informativo baseado em diretrizes científicas e literatura (RAG Híbrido: BM25 + "
        "Vetorial Local + RRF + Reranker), em conformidade com a Lei Federal nº 8.234/1991 (CFN)."
    ),
    version="0.1.0",
)

if CORS_ORIGENS:  # versão web do app (issue #167); lista vazia por padrão
    app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGENS, allow_methods=["GET", "POST", "PUT", "DELETE"],
                       allow_headers=["Authorization", "Content-Type"])
# O último middleware adicionado é o mais externo: registra também a resposta do CORS.
app.add_middleware(RegistroDeAcesso)

_consultant_instance: Optional[NutritionConsultantBaseline] = None


def get_consultant() -> NutritionConsultantBaseline:
    global _consultant_instance
    if _consultant_instance is None:
        _consultant_instance = NutritionConsultantBaseline(enable_ollama=True)
    return _consultant_instance


_servico_de_chat: Optional[ServicoDeChat] = None
_trava_do_servico = threading.Lock()


def get_servico_de_chat() -> ServicoDeChat:
    """Serviço do Chat geral e dos Chats de área (issue #99), montado na primeira chamada."""
    global _servico_de_chat
    with _trava_do_servico:  # endpoints síncronos rodam em threads: monta uma vez só
        if _servico_de_chat is None:
            from src.chat.fabrica import criar_servico

            _servico_de_chat = criar_servico(enable_ollama=True)
    return _servico_de_chat


_portador = HTTPBearer(auto_error=False, description="Token do Usuário emitido pelo App (issue #108).")


def usuario_autenticado(
    credenciais: Optional[HTTPAuthorizationCredentials] = Depends(_portador),
) -> Optional[str]:
    """Id do Usuário tirado do token `Authorization: Bearer ...` (issue #108).

    Devolve None só no modo de desenvolvimento explícito (`CULTIVA_AUTH_DESLIGADA=true` sem segredo),
    em que o `usuario_id` vem do cliente. O token não vai para log nem para a mensagem de erro.
    """
    try:
        configuracao = configuracao_do_ambiente()
    except AutenticacaoNaoConfigurada as erro:
        raise HTTPException(status_code=503, detail=str(erro)) from None
    if configuracao.modo == "desligada":
        return None
    if configuracao.modo == "nao_configurada":
        raise HTTPException(status_code=503, detail=(
            "Autenticação não configurada: defina CULTIVA_SUPABASE_URL ou CULTIVA_AUTH_SEGREDO (ou, só para "
            "uso local com dados sintéticos, CULTIVA_AUTH_DESLIGADA=true)."))
    if credenciais is None or credenciais.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Token ausente.", headers={"WWW-Authenticate": "Bearer"})
    token = credenciais.credentials
    try:
        if configuracao.segredo is not None and token.startswith("v1."):
            return verificar_token(token, configuracao.segredo)
        if configuracao.supabase_url is not None:
            return verificador_do_ambiente(configuracao.supabase_url).verificar(token)
        if configuracao.segredo is not None:
            return verificar_token(token, configuracao.segredo)
        raise TokenInvalido("Token inválido.")
    except JwksIndisponivel:
        raise HTTPException(status_code=503, detail="Validação de identidade indisponível.") from None
    except TokenInvalido:
        raise HTTPException(status_code=401, detail="Token inválido.", headers={"WWW-Authenticate": "Bearer"}) from None


_janelas_de_uso: dict = {}
_trava_de_uso = threading.Lock()


def limite_por_usuario(autenticado: Optional[str] = Depends(usuario_autenticado)) -> None:
    """Limite de pedidos por minuto por Usuário (`CULTIVA_LIMITE_POR_MINUTO`, 0 desliga). Em memória:
    a API roda com 1 worker (issue #167)."""
    limite = LIMITE_POR_MINUTO
    if limite <= 0:
        return
    chave = autenticado or "desenvolvimento"
    agora = time.monotonic()
    with _trava_de_uso:
        janela = [t for t in _janelas_de_uso.get(chave, []) if agora - t < 60]
        if len(janela) >= limite:
            _janelas_de_uso[chave] = janela
            raise HTTPException(status_code=429, detail="Muitos pedidos em pouco tempo. Aguarde um minuto.",
                                headers={"Retry-After": "60"})
        janela.append(agora)
        _janelas_de_uso[chave] = janela


def _usuario_do_pedido(autenticado: Optional[str], informado: Optional[str]) -> str:
    """O Usuário vem do token; o id informado no corpo ou na URL, se houver, precisa ser o mesmo."""
    if autenticado is None:  # modo de desenvolvimento
        if not informado:
            raise HTTPException(status_code=422, detail="Sem autenticação, informe o usuario_id.")
        return informado
    if informado is not None and informado != autenticado:
        raise HTTPException(status_code=403, detail="O usuario_id não corresponde ao token.")
    return autenticado


class MensagemDoChat(BaseModel):
    # Com autenticação, o Usuário vem do token; o campo fica por compatibilidade e, se vier, precisa
    # ser igual ao do token (issue #108).
    usuario_id: Optional[str] = Field(default=None, min_length=1, max_length=200)
    conversa_id: str = Field(..., min_length=1, max_length=200)
    mensagem: str = Field(..., min_length=1, max_length=4000)
    top_k: int = Field(default=TOP_K_FINAL, ge=1, le=10)
    # Aceito e ignorado: o App até a 1.2.1 o envia depois de um aceite que fala em Groq, que saiu do produto.
    # Esse aceite não vale para o DeepSeek.
    permitir_externo: bool = False
    # Modelo escolhido no App: "cultiva" (só o Ollama, nada sai) ou "externo" (vai direto ao provedor externo,
    # e a escolha vale como consentimento). Sem o campo, nada sai.
    modelo: Optional[Literal["cultiva", "externo"]] = None
    # O Usuário aceitou compartilhar o texto mascarado da conversa com a equipe, para melhorar o serviço
    # (traces do Langfuse, ADR 0003, decisão 8). Sem o aceite, os traces levam só metadados.
    compartilhar_texto: bool = False
    # Contexto efêmero do App (issue #179, adendo ao ADR 0005): não é persistido na API.
    contexto: Optional[ContextoDoApp] = None


class ConsultRequest(BaseModel):
    query: str = Field(..., min_length=3, description="Dúvida geral de consulta nutricional")
    top_k: int = Field(default=TOP_K_FINAL, ge=1, le=10)


class IncorrectAnswerFeedback(BaseModel):
    response_id: str = Field(..., min_length=1)
    detail: Optional[str] = Field(default=None, max_length=2000)


@app.get("/health")
def health_check() -> dict:
    consultant = get_consultant()
    graph_stats = (
        consultant.graph_engine.get_graph_stats()
        if consultant.graph_engine is not None
        else {}
    )
    vector_stats = (
        consultant.retriever.vector_store.get_stats()
        if consultant.retriever.vector_store is not None
        else {}
    )
    sources_inventory = inventario_de_fontes(consultant.chunks)
    return {
        "status": "ok",
        "phase": "PHASE_2_HYBRID_RAG_CHROMADB_PLUS_4LAYER_GRAPH_AND_TACO",
        "indexed_chunks": len(consultant.chunks),
        "curated_source_documents_count": len(sources_inventory),
        "vector_store": vector_stats,
        "taco_foods_loaded": len(consultant.taco_tool.foods) if consultant.taco_tool else 0,
        "knowledge_graph_stats": graph_stats,
        "deepseek_configured": modelo_externo_escolhivel(),
        "deepseek_model": DEEPSEEK_MODEL,
        "ollama_available": consultant.llm_client.is_ollama_available(),
        "primary_local_model": consultant.llm_client.primary_model,
    }


@app.post("/consult", response_model=ConsultantResponse)
def consult_endpoint(request: ConsultRequest) -> ConsultantResponse:
    consultant = get_consultant()
    response = consultant.consult(request.query, top_k=request.top_k)
    # Rastreabilidade (#11): grava o registro aqui, onde o botão de "resposta incorreta" o usa.
    save_response_trace(response)
    return response


@app.post("/feedback/incorrect")
def incorrect_answer_feedback(request: IncorrectAnswerFeedback) -> dict:
    if not register_incorrect_feedback(request.response_id, request.detail):
        raise HTTPException(status_code=404, detail="Resposta não encontrada para este response_id.")
    # RF-IA15: com o Langfuse ligado, o feedback vira o score "resposta_incorreta" no trace da resposta.
    registrar_feedback_incorreto(request.response_id, request.detail)
    return {"status": "registrado", "response_id": request.response_id}


@app.get("/chat/status")
def status_do_chat(_autenticado: Optional[str] = Depends(usuario_autenticado)) -> dict:
    """O Ollama está no ar? O App consulta de tempos em tempos para avisar a pessoa quando ele volta, depois de
    um período fora (issue #207). Sem o limite por minuto do chat: o resultado
    fica em cache por alguns segundos."""
    status = {"ia_local": ollama_no_ar_em_cache(OLLAMA_BASE_URL)}
    if modelo_externo_escolhivel():
        # O App só oferece a escolha do modelo quando o servidor diz qual provedor externo atende.
        status["ia_externa"] = "deepseek"
    return status


@app.post("/chat/{chat}", response_model=RespostaDoChat)
def chat_endpoint(chat: str, pedido: MensagemDoChat,
                  autenticado: Optional[str] = Depends(usuario_autenticado),
                  _limite: None = Depends(limite_por_usuario)) -> RespostaDoChat:
    """Chat geral (`geral`) ou Chat de área (`nutricao`, `saude-fisica`, `estudos`), com Histórico da Conversa."""
    usuario_id = _usuario_do_pedido(autenticado, pedido.usuario_id)
    chat = chat.replace("-", "_")
    if chat not in CHATS:
        raise HTTPException(status_code=404, detail=f"Chat desconhecido. Use: {', '.join(CHATS)}.")
    try:
        extras = {"contexto": pedido.contexto} if pedido.contexto is not None else {}
        if pedido.modelo is not None:
            extras["modelo"] = pedido.modelo
        resposta = get_servico_de_chat().enviar(chat, usuario_id, pedido.conversa_id, pedido.mensagem,
                                                top_k=pedido.top_k,
                                                compartilhar_texto=pedido.compartilhar_texto, **extras)
    except ConversaDeOutroUsuario:
        raise HTTPException(status_code=403, detail="Esta conversa_id pertence a outro Usuário.") from None
    except IaIndisponivel as erro:
        # Sem LLM o chat não responde com a extrativa: o app explica o motivo. `externo_disponivel` fica sempre
        # falso, para o App antigo não pedir um aceite que não leva a nada.
        return JSONResponse(status_code=503, content={
            "detail": "A IA não está disponível agora.", "codigo": "ia_local_indisponivel",
            "externo_disponivel": False, "limite_externo": erro.limite_externo})
    # RF-IA15: cada resposta de Agente de área entra no registro, como no /consult, para aceitar feedback.
    for resposta_da_area in resposta.respostas.values():
        save_response_trace(resposta_da_area)
    return resposta


@app.delete("/chat/usuarios/{usuario_id}/conversas/{conversa_id}")
def apagar_conversa(usuario_id: str, conversa_id: str,
                    autenticado: Optional[str] = Depends(usuario_autenticado)) -> dict:
    """Apaga uma Conversa do Usuário (LGPD). Conversa de outro Usuário não é apagada (0 mensagens)."""
    usuario_id = _usuario_do_pedido(autenticado, usuario_id)
    return {"apagadas": get_servico_de_chat().apagar_conversa(usuario_id, conversa_id)}


@app.delete("/chat/usuarios/{usuario_id}")
def apagar_usuario(usuario_id: str, autenticado: Optional[str] = Depends(usuario_autenticado)) -> dict:
    """Apaga todas as Conversas do Usuário (LGPD); o id da URL precisa ser o do token."""
    usuario_id = _usuario_do_pedido(autenticado, usuario_id)
    return {"apagadas": get_servico_de_chat().apagar_usuario(usuario_id)}


class ConsentimentoDaMemoria(BaseModel):
    """Aceite dos Fatos do Usuário (issue #112): memória e, à parte, condição de saúde (LGPD, art. 11)."""

    memoria: bool
    saude: bool = False


class PerfilDoOnboarding(BaseModel):
    """Perfil do onboarding enviado pelo App (issue #179, adendo ao ADR 0005)."""

    objetivo_alimentar: Optional[str] = Field(default=None, max_length=160)
    padrao_alimentar: Optional[str] = Field(default=None, max_length=160)
    jejum_horarios: Optional[str] = Field(default=None, max_length=160)
    restricao_alergia: Optional[List[str]] = Field(default=None, max_length=20)
    objetivo_treino: Optional[str] = Field(default=None, max_length=160)
    frequencia_treino: Optional[str] = Field(default=None, max_length=160)
    atividade_praticada: Optional[List[str]] = Field(default=None, max_length=20)
    limitacao_fisica: Optional[List[str]] = Field(default=None, max_length=20)
    condicao_saude: Optional[List[str]] = Field(default=None, max_length=20)

    def como_pares(self) -> tuple[List[tuple], List[str], List[str]]:
        """(pares a gravar, categorias a limpar, campos descartados).

        Valor que dispara o detector de prompt injection é descartado (RNF04, issue #216): o campo, ou o item
        da lista. Se todos os itens de uma lista forem descartados, a categoria não é gravada nem limpa, e o
        que já existia fica. Os nomes dos campos descartados voltam ao App; o texto, nunca."""
        pares: List[tuple] = []
        limpar: List[str] = []
        descartados: List[str] = []
        for campo in ("objetivo_alimentar", "padrao_alimentar", "jejum_horarios",
                      "objetivo_treino", "frequencia_treino"):
            valor = getattr(self, campo)
            if valor and valor.strip():
                if fato_seguro(valor):
                    pares.append((campo, valor.strip()))
                else:
                    descartados.append(campo)
        for campo in ("restricao_alergia", "atividade_praticada", "limitacao_fisica", "condicao_saude"):
            lista = getattr(self, campo)
            if lista is None:
                continue
            itens = [item.strip() for item in lista if item and item.strip()]
            if not itens:
                limpar.append(campo)
                continue
            seguros = [item for item in itens if fato_seguro(item)]
            if len(seguros) < len(itens):
                descartados.append(campo)
            for item in seguros:
                pares.append((campo, item))
        return pares, limpar, descartados


@app.put("/chat/usuarios/{usuario_id}/perfil", dependencies=[Depends(limite_por_usuario)])
def definir_perfil(usuario_id: str, pedido: PerfilDoOnboarding,
                   autenticado: Optional[str] = Depends(usuario_autenticado)) -> dict:
    """Grava Fatos do Usuário vindos do onboarding (`origem: perfil`, issue #179)."""
    usuario_id = _usuario_do_pedido(autenticado, usuario_id)
    pares, limpar, descartados = pedido.como_pares()
    try:
        fatos = get_servico_de_chat().definir_perfil(usuario_id, pares, categorias_limpar=limpar)
    except MemoriaNaoConsentida as erro:
        return JSONResponse(status_code=409, content={"detail": str(erro), "codigo": "memoria_nao_consentida"})
    # `descartados`: campos que o detector de prompt injection barrou (só os nomes; issue #216).
    return {"fatos": [f.como_dict() for f in fatos if f.origem == "perfil"], "descartados": descartados}


@app.put("/chat/usuarios/{usuario_id}/memoria")
def definir_memoria(usuario_id: str, pedido: ConsentimentoDaMemoria,
                    autenticado: Optional[str] = Depends(usuario_autenticado)) -> dict:
    """Registra ou revoga o aceite; revogar para a extração e o uso dos Fatos do Usuário."""
    usuario_id = _usuario_do_pedido(autenticado, usuario_id)
    servico = get_servico_de_chat()
    servico.definir_consentimento(usuario_id, pedido.memoria, pedido.saude)
    memoria, saude = servico.consentimento(usuario_id)
    return {"memoria": memoria, "saude": saude}


@app.get("/chat/usuarios/{usuario_id}/fatos")
def listar_fatos(usuario_id: str, autenticado: Optional[str] = Depends(usuario_autenticado)) -> dict:
    """Fatos do Usuário guardados e em vigor (LGPD, art. 9º), com o consentimento atual."""
    usuario_id = _usuario_do_pedido(autenticado, usuario_id)
    servico = get_servico_de_chat()
    memoria, saude = servico.consentimento(usuario_id)
    return {"memoria": memoria, "saude": saude, "fatos": [f.como_dict() for f in servico.listar_fatos(usuario_id)]}


@app.delete("/chat/usuarios/{usuario_id}/fatos/{fato_id}")
def apagar_fato(usuario_id: str, fato_id: int, autenticado: Optional[str] = Depends(usuario_autenticado)) -> dict:
    """Apaga um Fato do Usuário (LGPD, art. 18); fato de outro Usuário não é apagado."""
    usuario_id = _usuario_do_pedido(autenticado, usuario_id)
    return {"apagados": get_servico_de_chat().apagar_fato(usuario_id, fato_id)}


def _gerar_resumo_semanal_sync(pedido: PedidoResumoSemanal, usuario_id: str) -> RespostaResumoSemanal:
    servico = get_servico_de_chat()
    return gerar_resumo_semanal(
        pedido=pedido,
        usuario_id=usuario_id,
        llm=servico.llm,
        agentes=servico.agentes,
        fatos_store=servico.fatos,
        memoria_padrao=servico.memoria_padrao,
        prazo_fatos_dias=servico.prazo_fatos_dias,
        relogio=servico.relogio,
        exigir_llm=True,
    )


@app.post("/resumo/semanal", response_model=RespostaResumoSemanal, dependencies=[Depends(limite_por_usuario)])
async def resumo_semanal(
    pedido: PedidoResumoSemanal,
    autenticado: Optional[str] = Depends(usuario_autenticado),
) -> RespostaResumoSemanal:
    """Resumo semanal sincronizado entre as áreas consentidas (issue #181, adendo ao ADR 0005)."""
    usuario_id = _usuario_do_pedido(autenticado, pedido.usuario_id)
    try:
        return await run_in_threadpool(_gerar_resumo_semanal_sync, pedido, usuario_id)
    except IaIndisponivel as erro:
        return JSONResponse(
            status_code=503,
            content={
                "detail": "A IA não está disponível agora.",
                "codigo": "ia_local_indisponivel",
                "externo_disponivel": False,
                "limite_externo": erro.limite_externo,
            },
        )


async def _ler_pdf(arquivo: UploadFile) -> bytes:
    """Lê o PDF só em memória (RNF26: o original não é gravado)."""
    if arquivo.content_type not in (None, "", "application/pdf", "application/octet-stream"):
        raise HTTPException(status_code=415, detail="Envie um arquivo PDF.")
    dados = await arquivo.read(MAX_BYTES + 1)
    if len(dados) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="PDF grande demais.")
    return dados


def _buscar_por_area(pergunta: str) -> list:
    """Trechos do corpus da área da pergunta (roteamento por regras do #100); sem termo de área, Nutrição."""
    from src.orquestrador.roteamento import AREA_NUTRICAO, rotear_por_regras

    agentes = get_servico_de_chat().agentes
    areas = rotear_por_regras(pergunta).areas or [AREA_NUTRICAO]
    return [t for area in areas if area in agentes for t in agentes[area].retriever.retrieve(pergunta, top_k=3)]


def _perguntar_pdf(dados: bytes, pergunta: str):
    return perguntar_pdf(dados, pergunta, buscar=_buscar_por_area, risco_llm=get_consultant().risco_llm)


@app.post("/multimodal/pdf/resumo", dependencies=[Depends(limite_por_usuario)])
async def resumo_de_pdf(arquivo: UploadFile = File(...)) -> dict:
    """Resumo do PDF enviado, com página e citação literal em cada frase (issue #95, RF-IA14).
    Nada é salvo: a resposta vai para confirmação (RF-A10)."""
    dados = await _ler_pdf(arquivo)
    try:
        # PyMuPDF e a chamada ao modelo são bloqueantes: no threadpool, para não parar a API inteira.
        return (await run_in_threadpool(resumir_pdf, dados)).como_dict()
    except PDFInvalido as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro


@app.post("/multimodal/pdf/pergunta", dependencies=[Depends(limite_por_usuario)])
async def pergunta_sobre_pdf(arquivo: UploadFile = File(...), pergunta: str = Form(..., min_length=3)) -> dict:
    """Pergunta sobre o PDF enviado; a resposta cita o documento e, quando útil, Trechos do corpus."""
    dados = await _ler_pdf(arquivo)
    try:
        return (await run_in_threadpool(_perguntar_pdf, dados, pergunta)).como_dict()
    except PDFInvalido as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro


async def _ler_imagem(arquivo: UploadFile) -> bytes:
    """Lê a foto só em memória (RNF26)."""
    if arquivo.content_type not in (None, "", "image/png", "image/jpeg", "application/octet-stream"):
        raise HTTPException(status_code=415, detail="Envie uma foto em PNG ou JPEG.")
    dados = await arquivo.read(MAX_BYTES_IMAGEM + 1)
    if len(dados) > MAX_BYTES_IMAGEM:
        raise HTTPException(status_code=413, detail="Imagem grande demais.")
    return dados


@app.post("/multimodal/imagem/rotulo", dependencies=[Depends(limite_por_usuario)])
async def rotulo_por_foto(arquivo: UploadFile = File(...), explicar: bool = Form(True)) -> dict:
    """Tabela nutricional lida da foto (issue #96): só valores em que o OCR e a visão do modelo
    concordam, selo "ALTO EM" como está no rótulo e o que o corpus diz sobre o tema, com citação."""
    dados = await _ler_imagem(arquivo)
    try:
        # OCR, preparo da imagem e chamada de visão são bloqueantes: no threadpool, para não parar a API.
        return (await run_in_threadpool(ler_rotulo, dados, _buscar_por_area if explicar else None)).como_dict()
    except ImagemInvalida as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro


def _perguntar_fotos(fotos: List[bytes], pergunta: str):
    return perguntar_fotos(fotos, pergunta, buscar=_buscar_por_area, risco_llm=get_consultant().risco_llm)


async def _ler_fotos(arquivos: List[UploadFile]) -> List[bytes]:
    if len(arquivos) > MAX_FOTOS:
        raise HTTPException(status_code=422, detail=f"Envie no máximo {MAX_FOTOS} fotos.")
    return [await _ler_imagem(a) for a in arquivos]


@app.post("/multimodal/imagem/documento/resumo", dependencies=[Depends(limite_por_usuario)])
async def resumo_de_fotos(arquivos: List[UploadFile] = File(...)) -> dict:
    """Resumo de um documento impresso fotografado (uma foto por página), pelo fluxo do PDF."""
    try:
        return (await run_in_threadpool(resumir_fotos, await _ler_fotos(arquivos))).como_dict()
    except ImagemInvalida as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro


@app.post("/multimodal/imagem/documento/pergunta", dependencies=[Depends(limite_por_usuario)])
async def pergunta_sobre_fotos(arquivos: List[UploadFile] = File(...), pergunta: str = Form(..., min_length=3)) -> dict:
    dados = await _ler_fotos(arquivos)
    try:
        return (await run_in_threadpool(_perguntar_fotos, dados, pergunta)).como_dict()
    except ImagemInvalida as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro


@app.post("/multimodal/pdf/texto", dependencies=[Depends(limite_por_usuario)])
async def texto_de_pdf(arquivo: UploadFile = File(...)) -> dict:
    """Texto nativo do PDF, sem IA (importação de ficha de treino e de plano alimentar). Só páginas com texto
    selecionável entram; PDF escaneado orienta a usar o Scanner. Nada é salvo (RNF26, RF-A10)."""
    dados = await _ler_pdf(arquivo)
    try:
        paginas = await run_in_threadpool(extrair_paginas, dados)
    except PDFInvalido as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro
    com_texto = [p for p in paginas if not p.escaneada]
    if not com_texto:
        raise HTTPException(status_code=422, detail=(
            "Este PDF não tem texto selecionável. Fotografe as páginas no Scanner, opção Documento."))
    return {"texto": "\n\n".join(p.texto.strip() for p in com_texto), "paginas": len(paginas),
            "paginas_escaneadas": len(paginas) - len(com_texto), "requer_confirmacao": True}


def _transcrever_foto(dados: bytes, permitir_deepseek: bool):
    consentido = permitir_deepseek and modelo_externo_escolhivel()
    externo = visao_externa(ClienteJsonDeepSeek()) if consentido else None
    return transcrever(dados, visao_ollama(), externo, consentido, modelo_externo=DEEPSEEK_MODEL)


@app.post("/multimodal/imagem/documento/transcricao", dependencies=[Depends(limite_por_usuario)])
async def transcricao_de_foto(arquivo: UploadFile = File(...), permitir_deepseek: bool = Form(False)) -> dict:
    """Texto de uma foto de documento: OCR mais a visão do gemma local. Sem o modelo local, a visão do DeepSeek
    só entra com `permitir_deepseek=true` (ADR 0003, adendo); sem nenhum, devolve o texto do OCR com aviso."""
    dados = await _ler_imagem(arquivo)
    try:
        return (await run_in_threadpool(_transcrever_foto, dados, permitir_deepseek)).como_dict()
    except ImagemInvalida as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro


def _estruturar_plano(texto: str, permitir_deepseek: bool):
    locais = [(OLLAMA_MODEL, ClienteJsonOllama("plano_alimentar", modelo=OLLAMA_MODEL, num_predict=4500))]
    if OLLAMA_FALLBACK_MODEL and OLLAMA_FALLBACK_MODEL != OLLAMA_MODEL:
        locais.append((OLLAMA_FALLBACK_MODEL,
                       ClienteJsonOllama("plano_alimentar", modelo=OLLAMA_FALLBACK_MODEL, num_predict=4500)))
    externo = (DEEPSEEK_MODEL, ClienteJsonDeepSeek()) if modelo_externo_escolhivel() else None
    return estruturar_plano(texto, locais, externo, permitir_deepseek)


@app.post("/multimodal/plano-alimentar", dependencies=[Depends(limite_por_usuario)])
async def plano_alimentar(texto: Optional[str] = Form(None), arquivo: Optional[UploadFile] = File(None),
                          permitir_deepseek: bool = Form(False)) -> dict:
    """Plano alimentar estruturado a partir de `texto` (até 12.000 caracteres) ou de um PDF. O modelo copia, não
    calcula. Sem IA local, responde 503 com `deepseek_disponivel`, para o App pedir consentimento."""
    if (texto and texto.strip()) == bool(arquivo is not None and arquivo.filename):
        raise HTTPException(status_code=422, detail="Envie `texto` ou `arquivo`, só um dos dois.")
    try:
        if arquivo is not None and arquivo.filename:
            paginas = await run_in_threadpool(extrair_paginas, await _ler_pdf(arquivo))
            texto = "\n\n".join(p.texto.strip() for p in paginas if not p.escaneada)
            if not texto:
                raise HTTPException(status_code=422, detail=(
                    "Este PDF não tem texto selecionável. Fotografe as páginas no Scanner, opção Documento."))
        return (await run_in_threadpool(_estruturar_plano, texto or "", permitir_deepseek)).como_dict()
    except PDFInvalido as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro
    except PlanoInvalido as erro:
        raise HTTPException(status_code=erro.status, detail=str(erro)) from erro
    except IaLocalIndisponivel as erro:
        return JSONResponse(status_code=503, content={
            "detail": str(erro), "codigo": "ia_local_indisponivel", "externo_disponivel": False,
            "deepseek_disponivel": erro.externo_disponivel})


_transcritor_de_audio: Optional[_audio.Transcritor] = None


def get_transcritor_de_audio():
    """O transcritor local, criado na primeira chamada; os testes trocam por um falso."""
    global _transcritor_de_audio
    if _transcritor_de_audio is None:
        _transcritor_de_audio = _audio.transcritor_whisper()
    return _transcritor_de_audio


def _risco_llm():
    return get_consultant().risco_llm


async def _ler_audio(arquivo: UploadFile) -> bytes:
    """Lê o áudio só em memória (RNF26)."""
    tipo = (arquivo.content_type or "").split(";")[0].strip().lower()
    extensao = (arquivo.filename or "").rsplit(".", 1)[-1].lower() if "." in (arquivo.filename or "") else ""
    if tipo not in ("",) + _audio.TIPOS_ACEITOS and extensao not in _audio.FORMATOS:
        raise HTTPException(status_code=415, detail="Envie o áudio em webm, ogg, m4a, mp3 ou wav.")
    dados = await arquivo.read(_audio.MAX_BYTES + 1)
    if len(dados) > _audio.MAX_BYTES:
        raise HTTPException(status_code=413, detail="Áudio grande demais.")
    return dados


@app.post("/multimodal/audio/transcricao", dependencies=[Depends(limite_por_usuario)])
async def transcricao_de_audio(arquivo: UploadFile = File(...)) -> dict:
    """Transcrição local do áudio (até 2 minutos), com os portões dos chats (issue #155, RF-IA13, RF-IA04).
    Com risco, alerta ou injeção, volta só a mensagem fixa. Sem portão, a Transcrição vai para a pessoa
    corrigir e confirmar (RF-A10). O áudio não é gravado (RNF26) nem sai do servidor (ADR 0003)."""
    dados = await _ler_audio(arquivo)
    try:
        # Decodificação e transcrição são bloqueantes: no threadpool, para não parar a API.
        resultado = await run_in_threadpool(_audio.transcrever_audio, dados, get_transcritor_de_audio(), _risco_llm())
    except _audio.AudioInvalido as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro
    except _audio.TranscricaoIndisponivel as erro:
        return JSONResponse(status_code=503, content={"detail": str(erro), "codigo": "transcricao_indisponivel"})
    finally:
        del dados
    return resultado.como_dict()


class ConfirmacaoDeAudio(BaseModel):
    texto: str = Field(..., max_length=_audio.MAX_CARACTERES)


@app.post("/multimodal/audio/confirmacao", dependencies=[Depends(limite_por_usuario)])
async def confirmacao_de_audio(pedido: ConfirmacaoDeAudio) -> dict:
    """Portões de novo sobre o texto que a pessoa editou: a edição pode trazer o que o áudio não tinha.
    Nada é salvo aqui; com `confirmado`, o App grava o registro."""
    try:
        return await run_in_threadpool(_audio.confirmar_texto, pedido.texto, _risco_llm())
    except _audio.AudioInvalido as erro:
        raise HTTPException(status_code=422, detail=str(erro)) from erro


def cli_main() -> None:
    query = (
        " ".join(sys.argv[1:])
        if len(sys.argv) > 1
        else "Como a fibra solúvel da aveia age para reduzir o colesterol LDL e a glicemia?"
    )
    consultant = get_consultant()
    res = consultant.consult(query)
    print("=" * 76)
    print(f"PERGUNTA ORIGINAL : {res.original_query}")
    if res.guardrail_triggered:
        print(f"GUARDRAIL ATIVADO : {res.intent_category}")
        print(f"QUERY REENQUADRADA: {res.effective_query}")
        print(f"AVISO LEGAL       : {res.legal_compliance_notice}")
    print("-" * 76)
    print(f"MODELO UTILIZADO  : {res.model_used} | GRAU DE EVIDÊNCIA: {res.evidence_grade}")
    print("\n[0] CHUNKS MAIS RELEVANTES RECUPERADOS (BANCO VETORIAL CHROMADB + BM25 + RRF):")
    for idx, rc in enumerate(res.retrieved_chunks, start=1):
        c = rc.chunk
        snippet = c.raw_text[:220].replace("\n", " ") + ("..." if len(c.raw_text) > 220 else "")
        print(
            f"  {idx}. [{c.chunk_id}] {c.doc_id} | Seção: {c.section_path}\n"
            f"     Scores -> Rerank: {rc.rerank_score:.4f} | RRF: {rc.rrf_score:.4f} | "
            f"Vetorial (ChromaDB): {rc.vector_score:.4f} (rank={rc.vector_rank}) | "
            f"BM25: {rc.bm25_score:.4f} (rank={rc.bm25_rank})\n"
            f"     Trecho: \"{snippet}\""
        )
    print(f"\n[1] SÍNTESE DA EVIDÊNCIA:\n{res.evidence_summary}")
    print(f"\n[2] MECANISMO FISIOLÓGICO:\n{res.physiological_mechanism}")
    if res.graph_paths:
        print("\n[2.1] GRAFO DE CONHECIMENTO DE 4 CAMADAS (Alimento ➔ Composto ➔ Mecanismo ➔ Desfecho GRADE):")
        for gp in res.graph_paths:
            flag = "⚠️ CONTRAINDICADO" if gp.is_contraindicated_for_query else f"✅ {gp.evidence_grade}"
            print(
                f"  • [{flag}] {gp.food_node} ➔ {gp.compound_node} ➔ "
                f"{gp.mechanism_node} ➔ [{gp.effect_direction}] {gp.outcome_node}"
            )
    print(f"\n[3] ACHADOS DOS PROTOCOLOS CLÍNICOS:\n{res.protocol_findings}")
    if res.taco_records:
        print("\n[3.1] COMPOSIÇÃO DETERMINÍSTICA (TABELA TACO 4ª ED. / TBCA — POR 100g):")
        for rec in res.taco_records:
            nutr_str = ", ".join(f"{k}: {v}" for k, v in rec.nutrients_per_100g.items())
            print(
                f"  • {rec.description} ({rec.category}): {rec.energy_kcal} kcal, "
                f"Proteína: {rec.protein_g}g, Fibra: {rec.fiber_g}g | {nutr_str}"
            )
    print("\n[4] ALIMENTOS / COMPOSTOS RELACIONADOS:\n  • " + "\n  • ".join(res.food_sources_or_compounds))
    print("\n[5] CITAÇÕES RECUPERADAS (RAG HÍBRIDO):")
    for cite in res.citations:
        print(f"  - {cite}")
    print("=" * 76)


if __name__ == "__main__":
    cli_main()
