"""Agente de Estudos (Etapa 1), no mesmo modelo dos Agentes de Nutrição e Saúde Física.

Reaproveita o subgrafo de Nutrição (`src/agents/nutricao/grafo.py`) com os componentes da área:
Trechos de `corpus/estudos/rag` (fontes aprovadas, gate do ADR 0002), `GuardrailEstudos`, prompt
da área e vocabulário do "não sei". Sem TACO nem grafo causal.

Enquanto o corpus de Estudos não tiver fontes aprovadas (`self.chunks == []`), responde com
abstenção (ou com o aviso acolhedor de integridade acadêmica quando aplicável), sem falhar na
inicialização nem tentar gerar sem base.
"""

import hashlib
import inspect
from typing import Any, List, Mapping, Optional, Sequence

from src.agent.consultant_baseline import NutritionConsultantBaseline
from src.agent.llm_client import LocalLLMClient
from src.agents.estudos.guardrail import AVISO_INTEGRIDADE_ACADEMICA, GuardrailEstudos
from src.agents.estudos.prompt import ROTULO_PERGUNTA_ESTUDOS, SYSTEM_PROMPT_ESTUDOS
from src.config import (
    CORPUS_RAG_DIR_ESTUDOS,
    FILTRO_RELEVANCIA_ESTUDOS,
    FILTRO_RELEVANCIA_LIMIAR_ESTUDOS,
    INCLUDE_PENDING_SOURCES,
    RERANKER_ESTUDOS,
    TOP_K_FINAL,
)
from src.models.schemas import ConsultantResponse, DocumentChunk, RetrievedChunk
from src.orquestrador.roteamento import TERMOS_DE_ROTA_ESTUDOS
from src.rag.corpus_loader import carregar_chunks_do_corpus

MENSAGEM_NAO_SEI_ESTUDOS = (
    "Não encontrei nas fontes aprovadas do CULTIVA informação para responder a essa pergunta. Eu só "
    "respondo sobre estratégias de estudo e organização da aprendizagem com base em fontes verificadas.\n\n"
    "Para dúvidas sobre o conteúdo da disciplina ou avaliação, procure seu professor, monitoria ou tutoria."
)

PROMPT_VERSION_ESTUDOS = hashlib.sha256(
    (SYSTEM_PROMPT_ESTUDOS + inspect.getsource(LocalLLMClient._build_user_prompt)).encode("utf-8")
).hexdigest()


class _RetrieverVazio:
    """Retriever substituto quando ainda não há fontes aprovadas no corpus de Estudos."""

    vector_store = None

    def retrieve(self, query: str, top_k: int = TOP_K_FINAL, max_chunks_per_doc: int = 2) -> List[RetrievedChunk]:
        return []

    def similaridade_maxima(self, query: str) -> float:
        return 0.0


class ConsultorEstudos(NutritionConsultantBaseline):
    area = "estudos"
    termos_dominio = TERMOS_DE_ROTA_ESTUDOS
    mensagem_nao_sei = MENSAGEM_NAO_SEI_ESTUDOS
    prompt_version = PROMPT_VERSION_ESTUDOS

    def __init__(
        self,
        chunks: Optional[List[DocumentChunk]] = None,
        incluir_pendentes: bool = INCLUDE_PENDING_SOURCES,
        enable_ollama: bool = True,
        reranker_na_busca: Optional[bool] = None,
        filtro_relevancia: Optional[bool] = None,
    ) -> None:
        if chunks is None:
            chunks = carregar_chunks_do_corpus(
                incluir_pendentes=incluir_pendentes,
                rag_dir=CORPUS_RAG_DIR_ESTUDOS,
                permitir_vazio=True,
            )
        if chunks:
            super().__init__(
                chunks=chunks,
                incluir_pendentes=incluir_pendentes,
                enable_ollama=enable_ollama,
                enable_taco_tool=False,
                enable_graph_engine=False,
                com_portao_de_risco=False,
                reranker_na_busca=RERANKER_ESTUDOS if reranker_na_busca is None else reranker_na_busca,
                filtro_relevancia=FILTRO_RELEVANCIA_ESTUDOS if filtro_relevancia is None else filtro_relevancia,
            )
            self.filtro_limiar = FILTRO_RELEVANCIA_LIMIAR_ESTUDOS
        else:
            from src.agent.traceability import corpus_version_do_indice
            from src.ingestion.contextual_chunker import ContextualChunker

            self.chunker = ContextualChunker()
            self.chunks = []
            self.incluir_pendentes = incluir_pendentes
            self.corpus_version = corpus_version_do_indice(self.chunks)
            self.retriever = _RetrieverVazio()  # type: ignore[assignment]
            self.filtro_reranker = None
            self.reranker_cruzado = None
            self.filtro_limiar = FILTRO_RELEVANCIA_LIMIAR_ESTUDOS
            self.reformulacao_llm = None
            self.avaliador_llm = None
            self.taco_tool = None
            self.graph_engine = None
            self.risco_llm = None
            self.enable_rag = True
            self.modo_llm_puro = False
            self.enable_taco_tool = False
            self.enable_graph_engine = False
        self.guardrail = GuardrailEstudos()
        self.llm_client = LocalLLMClient(
            enable_ollama=enable_ollama,
            system_prompt=SYSTEM_PROMPT_ESTUDOS,
            rotulo_pergunta=ROTULO_PERGUNTA_ESTUDOS,
        )

    def responder(
        self,
        pergunta: str,
        top_k: int,
        consultas_extras: List[str],
        historico: List,
        fatos: Sequence = (),
        contexto_app: Optional[Mapping[str, Any]] = None,
    ) -> ConsultantResponse:
        avaliacao = self.guardrail.assess_and_reframe(
            pergunta,
            condicao_de_saude=any(getattr(f, "condicao_de_saude", False) for f in fatos),
        )
        if avaliacao.intent_category == "RESTRICTED_ACADEMIC_INTEGRITY":
            return self._resposta_fixa(
                pergunta,
                AVISO_INTEGRIDADE_ACADEMICA,
                guardrail_triggered=True,
                intent_category="RESTRICTED_ACADEMIC_INTEGRITY",
                legal_compliance_notice=None,
                abstencao=False,
                retrieval_mode="ACADEMIC_INTEGRITY_GUARDRAIL",
            )
        if not self.chunks:
            return self._resposta_fixa(
                pergunta,
                self.mensagem_nao_sei,
                guardrail_triggered=avaliacao.is_restricted_by_law_8234,
                intent_category="NO_EVIDENCE",
                legal_compliance_notice=avaliacao.legal_notice_required,
                abstencao=True,
                similaridade_maxima=0.0,
                retrieval_mode="ABSTENTION_FIXED_MESSAGE",
            )
        return super().responder(pergunta, top_k, consultas_extras, historico, fatos=fatos,
                                 contexto_app=contexto_app)
