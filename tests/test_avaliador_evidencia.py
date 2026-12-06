"""Avaliador de evidência antes da síntese (issue #130), com LLM falso."""

import json

import pytest

from src.models.schemas import DocumentChunk, RetrievedChunk
from src.rag.avaliador_evidencia import SISTEMA_AVALIADOR, avaliar


def _trecho(n: int) -> RetrievedChunk:
    chunk = DocumentChunk(
        chunk_id=f"fonte-p{n:03d}-01", doc_id="fonte", title="Fonte", source_organization="Org",
        publication_year=2020, clinical_domain="nutricao", evidence_level="GUIDELINE_CONSENSUS",
        section_path="s", raw_text=f"Texto do trecho {n}.", contextualized_text=f"Fonte. Texto do trecho {n}.",
    )
    return RetrievedChunk(chunk=chunk)


TRECHOS = [_trecho(1), _trecho(2), _trecho(3)]


def _llm(saida):
    vistos = []

    def llm(sistema, usuario):
        vistos.append((sistema, json.loads(usuario)))
        if isinstance(saida, Exception):
            raise saida
        return saida

    llm.vistos = vistos
    return llm


def test_mantem_sim_e_em_parte_na_ordem_da_busca():
    llm = _llm({"trechos": [{"id": "T1", "nota": "nao"}, {"id": "T2", "nota": "em_parte"}, {"id": "t3", "nota": "SIM"}]})
    avaliacao = avaliar("pergunta", TRECHOS, llm)
    assert [r.chunk.chunk_id for r in avaliacao.mantidos] == ["fonte-p002-01", "fonte-p003-01"]
    assert [r.chunk.chunk_id for r in avaliacao.descartados] == ["fonte-p001-01"]
    assert avaliacao.notas == {"fonte-p001-01": "nao", "fonte-p002-01": "em_parte", "fonte-p003-01": "sim"}
    assert not avaliacao.lacuna


def test_todos_nao_e_lacuna():
    llm = _llm({"trechos": [{"id": f"T{i}", "nota": "nao"} for i in (1, 2, 3)]})
    assert avaliar("pergunta", TRECHOS, llm).lacuna


def test_llm_recebe_a_pergunta_e_os_trechos_numerados():
    llm = _llm({"trechos": [{"id": f"T{i}", "nota": "sim"} for i in (1, 2, 3)]})
    avaliar("posso trocar arroz por pão?", TRECHOS, llm)
    sistema, entrada = llm.vistos[0]
    assert sistema == SISTEMA_AVALIADOR
    assert entrada["pergunta"] == "posso trocar arroz por pão?"
    assert [t["id"] for t in entrada["trechos"]] == ["T1", "T2", "T3"]
    assert entrada["trechos"][1]["texto"] == "Fonte. Texto do trecho 2."


@pytest.mark.parametrize("saida", [
    None,
    {"outra": []},
    {"trechos": "sim"},
    {"trechos": [{"id": "T1", "nota": "sim"}, {"id": "T2", "nota": "talvez"}, {"id": "T3", "nota": "sim"}]},
    {"trechos": [{"id": "T1", "nota": "sim"}, {"id": "T2", "nota": "sim"}]},  # falta o T3
    {"trechos": ["T1"]},
    RuntimeError("Ollama fora"),
])
def test_saida_invalida_ou_falha_devolve_none(saida):
    assert avaliar("pergunta", TRECHOS, _llm(saida)) is None


def test_sem_llm_ou_sem_trechos_nao_avalia():
    assert avaliar("pergunta", TRECHOS, None) is None
    assert avaliar("pergunta", [], _llm({"trechos": []})) is None


# --- Versões v2 e v3 -------------------------------------------------------------------------------

def test_v2_mantem_so_o_sim_e_usa_o_prompt_proprio():
    from src.rag.avaliador_evidencia import SISTEMA_AVALIADOR_V2

    llm = _llm({"trechos": [{"id": "T1", "nota": "em_parte"}, {"id": "T2", "nota": "sim"}, {"id": "T3", "nota": "nao"}]})
    avaliacao = avaliar("pergunta", TRECHOS, llm, versao="v2")
    assert [r.chunk.chunk_id for r in avaliacao.mantidos] == ["fonte-p002-01"]
    assert avaliacao.notas["fonte-p001-01"] == "em_parte"
    assert llm.vistos[0][0] == SISTEMA_AVALIADOR_V2


def test_v2_com_so_em_parte_e_lacuna():
    llm = _llm({"trechos": [{"id": f"T{i}", "nota": "em_parte"} for i in (1, 2, 3)]})
    assert avaliar("pergunta", TRECHOS, llm, versao="v2").lacuna


def _citacao(n):
    return f"Texto do trecho {n}."


def test_v3_mantem_so_o_trecho_com_citacao_que_confere():
    from src.rag.avaliador_evidencia import MIN_CARACTERES_CITACAO, SISTEMA_AVALIADOR_V3

    longo = _trecho(1)
    longo.chunk.contextualized_text = "Fonte. O jejum antes do treino de força não reduziu o desempenho em adultos."
    trechos = [longo, _trecho(2), _trecho(3)]
    llm = _llm({"trechos": [
        {"id": "T1", "citacao": "o jejum antes do treino de força  não reduziu o desempenho"},  # caixa e espaços
        {"id": "T2", "citacao": "Frase inventada que não está no trecho dois."},
        {"id": "T3", "citacao": ""},
    ]})
    avaliacao = avaliar("pergunta", trechos, llm, versao="v3")
    assert [r.chunk.chunk_id for r in avaliacao.mantidos] == ["fonte-p001-01"]
    assert avaliacao.notas == {"fonte-p001-01": "sim", "fonte-p002-01": "nao", "fonte-p003-01": "nao"}
    assert llm.vistos[0][0] == SISTEMA_AVALIADOR_V3
    assert len(_citacao(2)) < MIN_CARACTERES_CITACAO  # citação curta demais não prova nada


def test_v3_citacao_curta_ou_ausente_nao_conta():
    llm = _llm({"trechos": [{"id": "T1", "citacao": "Texto do trecho 1."}, {"id": "T2", "citacao": "Fonte."},
                            {"id": "T3", "citacao": ""}]})
    assert avaliar("pergunta", TRECHOS, llm, versao="v3").lacuna


@pytest.mark.parametrize("saida", [
    {"trechos": [{"id": "T1", "nota": "sim"}, {"id": "T2", "nota": "sim"}, {"id": "T3", "nota": "sim"}]},  # sem citacao
    {"trechos": [{"id": "T1", "citacao": 3}, {"id": "T2", "citacao": ""}, {"id": "T3", "citacao": ""}]},
    {"trechos": [{"id": "T1", "citacao": ""}]},  # falta nota de Trechos
])
def test_v3_saida_invalida_devolve_none(saida):
    assert avaliar("pergunta", TRECHOS, _llm(saida), versao="v3") is None


def test_versao_desconhecida_e_erro():
    with pytest.raises(ValueError):
        avaliar("pergunta", TRECHOS, _llm({"trechos": []}), versao="v9")


# --- No subgrafo do agente -------------------------------------------------------------------------

from src.agent.consultant_baseline import NutritionConsultantBaseline  # noqa: E402
from src.agents.fisica.consultor import ConsultorSaudeFisica  # noqa: E402
from src.rag.relevancia import mensagem_lacuna  # noqa: E402
from src.retrieval.hybrid_retriever import HybridRetriever  # noqa: E402
from tests.test_relevancia import CHUNKS  # noqa: E402


def _avaliador_por_palavra(palavra, chamadas=None):
    """Nota 'sim' para o Trecho que contém a palavra, 'nao' para os outros."""
    def llm(sistema, usuario):
        entrada = json.loads(usuario)
        if chamadas is not None:
            chamadas.append(entrada)
        return {"trechos": [{"id": t["id"], "nota": "sim" if palavra in t["texto"].lower() else "nao"}
                            for t in entrada["trechos"]]}
    return llm


def _consultor(avaliador):
    consultor = ConsultorSaudeFisica(chunks=CHUNKS, enable_ollama=False, filtro_relevancia=False)
    consultor.retriever = HybridRetriever(CHUNKS, use_vector_store=False, vector_mode="legacy_lsa")
    consultor.avaliador_llm = avaliador
    return consultor


def test_so_os_trechos_que_respondem_vao_para_a_sintese():
    resposta = _consultor(_avaliador_por_palavra("resistance")).responder("treinar perna", 4, [], [])
    assert [r.chunk.chunk_id for r in resposta.retrieved_chunks] == ["fonte-3-p003-01"]
    assert not resposta.abstencao


def test_nenhum_trecho_responde_e_a_lacuna_explicita():
    resposta = _consultor(_avaliador_por_palavra("nenhum")).responder("treinar perna", 4, [], [])
    assert resposta.abstencao and resposta.fundamentacao_status == "lacuna_de_evidencia"
    assert resposta.evidence_summary == mensagem_lacuna("saude_fisica")
    assert resposta.retrieved_chunks == []


def test_falha_do_avaliador_deixa_todos_os_trechos():
    sem = _consultor(None).responder("treinar perna", 4, [], [])
    falhou = _consultor(lambda s, u: None).responder("treinar perna", 4, [], [])
    assert [r.chunk.chunk_id for r in falhou.retrieved_chunks] == [r.chunk.chunk_id for r in sem.retrieved_chunks]
    assert falhou.retrieved_chunks and not falhou.abstencao


def test_avaliador_recebe_a_pergunta_com_dados_pessoais_mascarados():
    chamadas = []
    _consultor(_avaliador_por_palavra("resistance", chamadas)).responder(
        "Sou ana.souza@exemplo.com e quero treinar perna", 4, [], [])
    assert chamadas and "ana.souza@exemplo.com" not in chamadas[0]["pergunta"]
    assert "[EMAIL]" in chamadas[0]["pergunta"]


def test_flags_por_area_desligadas_por_padrao(monkeypatch):
    import src.agent.consultant_baseline as cb

    monkeypatch.setattr(cb, "AVALIADOR_EVIDENCIA_NUTRICAO", False)
    monkeypatch.setattr(cb, "AVALIADOR_EVIDENCIA_SAUDE_FISICA", True)
    nutricao = NutritionConsultantBaseline(chunks=CHUNKS, enable_ollama=True, enable_taco_tool=False,
                                           enable_graph_engine=False)
    fisica = ConsultorSaudeFisica(chunks=CHUNKS, enable_ollama=True)
    assert nutricao.avaliador_llm is None and fisica.avaliador_llm is not None
    # Sem o Ollama local, nunca há avaliador (ADR 0004).
    assert ConsultorSaudeFisica(chunks=CHUNKS, enable_ollama=False, avaliador_evidencia=True).avaliador_llm is None


def test_lacuna_de_evidencia_vira_lacuna_do_corpus():
    from src.chat.lacunas import tipo_de_lacuna

    resposta = _consultor(_avaliador_por_palavra("nenhum")).responder("treinar perna", 4, [], [])
    assert tipo_de_lacuna(resposta) == "lacuna_de_evidencia"


def test_todos_os_trechos_descartados_com_grafo_segue_so_com_o_grafo():
    """Sem Trecho que responda, mas com caminhos do grafo causal: não é lacuna, e a síntese roda sem Trechos."""
    from unittest.mock import MagicMock

    from src.models.schemas import CausalGraphPath

    caminho = CausalGraphPath(
        path_id="PATH_X", food_node="Cúrcuma", compound_node="Curcumina", mechanism_node="m",
        outcome_node="o", effect_direction="MODULATES", relationship_nature="CLINICAL_GUIDELINE_CONSENSUS",
        evidence_grade="GRADE_B", studied_protocol="p", source_reference="r")
    consultor = _consultor(_avaliador_por_palavra("nenhum"))
    consultor.graph_engine = MagicMock()
    consultor.graph_engine.traverse_for_query.return_value = ([caminho], "contexto do grafo")
    resposta = consultor.responder("treinar perna", 4, [], [])
    assert resposta.retrieved_chunks == []
    assert resposta.fundamentacao_status != "lacuna_de_evidencia"
    assert resposta.evidence_summary
