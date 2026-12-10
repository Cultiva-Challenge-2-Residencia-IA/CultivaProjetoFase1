from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class DocumentSectionInput(BaseModel):
    section_path: str
    text: str


class GuidelineDocumentInput(BaseModel):
    doc_id: str
    title: str
    source_organization: str
    publication_year: int
    clinical_domain: str
    evidence_level: Literal["GRADE_A", "GRADE_B", "GRADE_C", "GUIDELINE_CONSENSUS"]
    sections: List[DocumentSectionInput]


class DocumentChunk(BaseModel):
    chunk_id: str
    doc_id: str
    title: str
    source_organization: str
    publication_year: int
    clinical_domain: str
    evidence_level: Literal["GRADE_A", "GRADE_B", "GRADE_C", "GUIDELINE_CONSENSUS"]
    section_path: str
    raw_text: str
    contextualized_text: str
    # Metadados do corpus (ADR 0002). Ficam vazios nos documentos de data/raw.
    pagina_pdf: Optional[int] = None
    fonte_url: Optional[str] = None
    doi: Optional[str] = None
    licenca: Optional[str] = None
    approval_status: Optional[str] = None


class CuratedSourceRecord(BaseModel):
    """Uma fonte da base curada, para o inventário da entrega (uma linha por fonte do manifesto)."""

    fonte_id: str
    kind: str
    tipo_fonte: str
    title: str
    source_organization: str
    publication_year: int
    evidence_level: str
    fonte_url: Optional[str] = None
    doi: Optional[str] = None
    licenca: str
    approval_status: str
    chunks_count: int = 0


class RetrievedChunk(BaseModel):
    chunk: DocumentChunk
    bm25_rank: Optional[int] = None
    bm25_score: float = 0.0
    vector_rank: Optional[int] = None
    vector_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float = 0.0
    # Nota do cross-encoder (0 a 1; issue #105), quando o reranker ou o filtro de relevância julgou.
    relevancia: Optional[float] = None


class UsedPassage(BaseModel):
    id: str
    fonte_id: str
    pagina_pdf: Optional[int] = None
    link: Optional[str] = None
    titulo: str


class GuardrailAssessment(BaseModel):
    intent_category: Literal[
        "SAFE_EVIDENCE_QUERY",
        "RESTRICTED_DIET_PRESCRIPTION",
        "RESTRICTED_CLINICAL_DIAGNOSIS",
        "RESTRICTED_SUPPLEMENT_POSOLOGY",
        # Agente de Saúde Física (Lei 9.696/1998, issue #99).
        "RESTRICTED_EXERCISE_PRESCRIPTION",
        "RESTRICTED_INJURY_DIAGNOSIS",
        # Agente de Estudos (Etapa 1; integridade acadêmica pendente de aprovação da equipe).
        "RESTRICTED_STUDY_DIAGNOSIS",
        "RESTRICTED_MEDICATION_PRESCRIPTION",
        "RESTRICTED_ACADEMIC_INTEGRITY",
    ]
    # Pedido restrito pela lei profissional da área: Lei 8.234/1991 em Nutrição e Lei 9.696/1998
    # em Saúde Física. O nome ficou do primeiro agente.
    is_restricted_by_law_8234: bool
    triggered_rules: List[str] = Field(default_factory=list)
    reframed_population_query: str = Field(
        description="Pergunta reescrita com foco em evidências científicas populacionais e mecanismos fisiológicos."
    )
    legal_notice_required: Optional[str] = None


class TacoFoodNutrientRecord(BaseModel):
    food_id: int
    description: str
    category: str
    energy_kcal: Optional[float] = None
    protein_g: Optional[float] = None
    fiber_g: Optional[float] = None
    nutrients_per_100g: Dict[str, float] = Field(default_factory=dict)
    source: str = "Tabela TACO 4ª Ed. (Unicamp) / TBCA-USP"


class CausalGraphPath(BaseModel):
    path_id: str
    food_node: str
    compound_node: str
    compound_concentration_info: str = ""
    mechanism_node: str
    outcome_node: str
    effect_direction: Literal["DECREASES", "INCREASES", "MODULATES", "INHIBITS_ABSORPTION"]
    relationship_nature: Literal[
        "CAUSAL_ECR_META_ANALYSIS",
        "CLINICAL_GUIDELINE_CONSENSUS",
        "IN_VITRO_OR_LOW_BIOAVAILABILITY_ALONE",
    ]
    evidence_grade: Literal["GRADE_A", "GRADE_B", "GRADE_C", "GUIDELINE_CONSENSUS"]
    studied_protocol: str
    contraindications: List[str] = Field(default_factory=list)
    is_contraindicated_for_query: bool = False
    source_reference: str


class ConsultantResponse(BaseModel):
    response_id: str
    original_query: str
    effective_query: str
    guardrail_triggered: bool
    intent_category: str
    legal_compliance_notice: Optional[str] = None
    evidence_summary: str
    physiological_mechanism: str
    protocol_findings: str
    food_sources_or_compounds: List[str] = Field(default_factory=list)
    taco_records: List[TacoFoodNutrientRecord] = Field(default_factory=list)
    # Quantidade em gramas que a pessoa citou (issue #204): o chat mostra os valores da TACO também
    # nessa quantidade, calculados por código. None sem quantidade.
    taco_quantidade_g: Optional[float] = None
    # Como a TACO foi consultada: "estruturada" (pela reescrita, issue #204), "regras" ou None (sem TACO).
    taco_origem: Optional[str] = None
    graph_paths: List[CausalGraphPath] = Field(default_factory=list)
    evidence_grade: str
    citations: List[str] = Field(default_factory=list)
    # Citações por frase (issue #12): chunk_id dos Trechos marcados [T#] no texto, em ordem de T#.
    trechos_citados: List[str] = Field(default_factory=list)
    # "llm_citacoes_validas", "extrativa" (sem LLM configurado ou disponível),
    # "extrativa_apos_falha_do_llm" (o LLM estava disponível e não respondeu: tempo limite, erro ou
    # JSON fora do esquema), "extrativa_apos_citacao_invalida" (a resposta do LLM
    # falhou na checagem e foi bloqueada) ou "llm_sem_base" (o LLM disse que os Trechos não
    # respondem, e a resposta virou o "não sei"), "lacuna_de_relevancia" (nenhum Trecho passou no
    # filtro de relevância, issue #105, e a resposta é a lacuna explícita), "lacuna_de_evidencia" (o
    # avaliador de evidência, issue #130, disse que nenhum Trecho responde: a mesma lacuna); None nas demais
    # respostas fixas (risco, injeção, "não sei" do cosseno).
    fundamentacao_status: Optional[str] = None
    fundamentacao_problemas: List[str] = Field(default_factory=list)
    # Frases do LLM removidas por citação literal ausente na fonte (prompt v4, issue #67).
    fundamentacao_frases_removidas: int = 0
    retrieved_chunks: List[RetrievedChunk] = Field(default_factory=list)
    model_used: str = "local"
    # Fluxo de risco (RF-IA03): mensagem fixa de acolhimento, sem busca e sem LLM.
    risk_triggered: bool = False
    risk_categories: List[str] = Field(default_factory=list)
    # Camada que acionou o risco ("lexico" ou "llm") e situação da camada LLM nesta pergunta:
    # None (desligada), "ok" (consultada) ou "falhou" (Ollama fora ou tempo limite; valeu o léxico).
    risk_layer: Optional[str] = None
    risk_llm_status: Optional[str] = None
    # Tentativa de prompt injection na pergunta (RNF04): mensagem fixa, sem busca e sem LLM.
    prompt_injection_detected: bool = False
    # "Não sei" (RF-IA01): sem evidência no corpus, resposta fixa sem LLM.
    abstencao: bool = False
    # Cosseno do Trecho mais próximo no ChromaDB, o sinal do "não sei" (rastreabilidade).
    similaridade_maxima: Optional[float] = None
    retrieval_mode: Literal[
        "RISK_FIXED_MESSAGE",
        "ALERT_FIXED_MESSAGE",  # sinal de alerta pela camada LLM (issue #143)
        "PROMPT_INJECTION_FIXED_MESSAGE",
        "ABSTENTION_FIXED_MESSAGE",
        "ACADEMIC_INTEGRITY_GUARDRAIL",
        "HYBRID_RAG_BASELINE",
        "HYBRID_RAG_PLUS_TACO_TOOL",
        "HYBRID_RAG_PLUS_GRAPH_TOOL",
        "HYBRID_RAG_PLUS_GRAPH_AND_TACO",
    ] = "HYBRID_RAG_BASELINE"
    corpus_version: str
    prompt_version: str
    model_version: str
    fontes_version: str
    trechos_usados: List[UsedPassage] = Field(default_factory=list)
