"""Experimento de contexto oráculo (issue #131): a troca da busca, sem Ollama."""

from types import SimpleNamespace

from src.evaluation.oraculo import BuscaOraculo
from src.models.schemas import DocumentChunk, RetrievedChunk


def _chunk(chunk_id: str) -> DocumentChunk:
    return DocumentChunk(chunk_id=chunk_id, doc_id="d", title="t", source_organization="o", publication_year=2020, clinical_domain="nutricao",
                         evidence_level="GRADE_B", section_path="s", raw_text=chunk_id, contextualized_text=chunk_id)


def _agente(ids):
    chunks = [_chunk(i) for i in ids]
    reais = [RetrievedChunk(chunk=c) for c in chunks]
    retriever = SimpleNamespace(retrieve=lambda consulta, top_k=4: list(reais))
    return SimpleNamespace(retriever=retriever, chunks=chunks)


def test_busca_real_quando_inativa_e_gabarito_da_area_quando_ativa():
    agente = _agente(["n1", "n2", "n3"])
    busca = BuscaOraculo(agente, distratores=False)
    assert [r.chunk.chunk_id for r in agente.retriever.retrieve("q")] == ["n1", "n2", "n3"]
    busca.ids = ["n3", "f9"]  # f9 é de outra área: este agente não o recebe
    assert [r.chunk.chunk_id for r in agente.retriever.retrieve("q")] == ["n3"]
    busca.ids = []  # sem cobertura: contexto vazio
    assert agente.retriever.retrieve("q") == []


def test_distratores_sao_os_dois_primeiros_reais_fora_do_gabarito():
    agente = _agente(["n1", "n2", "n3", "n4"])
    busca = BuscaOraculo(agente, distratores=True)
    busca.ids = ["n2"]
    assert [r.chunk.chunk_id for r in agente.retriever.retrieve("q")] == ["n2", "n1", "n3"]
