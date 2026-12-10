"""Filtro de população do Trecho em Nutrição (issue #202): rótulo na geração, vocabulário e subgrafo."""

import importlib.util
from pathlib import Path

import pytest

from src.models.schemas import DocumentChunk, RetrievedChunk
from src.rag.populacao import filtrar_por_populacao, permitido, populacoes_citadas

SCRIPT = Path(__file__).resolve().parents[1] / "corpus/scripts/prepare_rag.py"
_spec = importlib.util.spec_from_file_location("prepare_rag_populacao", SCRIPT)
prepare_rag = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prepare_rag)


# --- Rótulo na geração dos Trechos (populacao.yaml) --------------------------------------------------

REGRAS = {
    "fonte": ["hipertensao"],
    "secoes": [{"padrao": "gesta", "populacao": ["gestacao_lactacao"]},
               {"padrao": "^idosos$", "populacao": ["idosos"]}],
    "trechos": {"f-p010-01": ["criancas"], "f-p011-01": ["geral"]},
}


def test_populacao_do_trecho_segue_id_secao_fonte_e_geral():
    assert prepare_rag.populacao_do_trecho(REGRAS, "f-p010-01", "Ômega 3 na gestação") == ["criancas"]
    assert prepare_rag.populacao_do_trecho(REGRAS, "f-p011-01", "Ômega 3 na gestação") == ["geral"]
    assert prepare_rag.populacao_do_trecho(REGRAS, "f-p001-01", "ÔMega 3 na GESTAÇÃO") == ["gestacao_lactacao"]
    assert prepare_rag.populacao_do_trecho(REGRAS, "f-p001-01", "IDOSOS") == ["idosos"]
    assert prepare_rag.populacao_do_trecho(REGRAS, "f-p001-01", "Sal") == ["hipertensao"]
    assert prepare_rag.populacao_do_trecho({}, "f-p001-01", "Sal") == ["geral"]


def test_populacao_invalida_ou_geral_combinado_e_erro():
    with pytest.raises(ValueError, match="inválida"):
        prepare_rag.populacao_do_trecho({"fonte": ["obesidade"]}, "f-p001-01", "")
    with pytest.raises(ValueError, match="geral"):
        prepare_rag.populacao_do_trecho({"trechos": {"x": ["geral", "idosos"]}}, "x", "")


def test_trecho_do_exemplo_da_issue_e_de_gestacao():
    import json

    caminho = (Path(__file__).resolve().parents[1] / "corpus/nutricao/rag"
               / "ms_ufmg_desmistificando_duvidas_alimentacao_nutricao_2016.jsonl")
    trechos = {t["id"]: t for t in map(json.loads, caminho.read_text(encoding="utf-8").splitlines())}
    for n in (1, 2, 3):
        assert trechos[f"ms-ufmg-desmistificando-duvidas-alimentacao-nutricao-2016-p111-0{n}"]["populacao"] == [
            "gestacao_lactacao"]


# --- Vocabulário da pergunta e filtro ----------------------------------------------------------------

@pytest.mark.parametrize(("texto", "esperado"), [
    ("Posso comer 5kg de salmão?", set()),
    ("estou grávida de 5 meses, posso comer salmão?", {"gestacao_lactacao"}),
    ("amamentando posso tomar café?", {"gestacao_lactacao"}),
    ("meu filho de 3 anos pode comer ovo?", {"criancas"}),
    ("minha filha de 15 anos quer emagrecer", {"adolescentes"}),
    ("minha avó quer comer mais proteína", {"idosos"}),
    ("tenho diabetes tipo 2, posso comer tapioca?", {"diabetes"}),
    ("tenho pressão alta, posso usar sal rosa?", {"hipertensao"}),
    ("meu colesterol alto melhora com aveia?", {"dislipidemia"}),
])
def test_populacoes_citadas(texto, esperado):
    assert populacoes_citadas([texto]) == esperado


def test_fato_do_usuario_tambem_cita_a_populacao():
    assert populacoes_citadas(["posso comer salmão?", "- Está grávida de 20 semanas"]) == {"gestacao_lactacao"}


def _chunk(n, texto, populacao):
    return DocumentChunk(
        chunk_id=f"fonte-p{n:03d}-01", doc_id=f"fonte-{n}", title="Fonte", source_organization="Org",
        publication_year=2020, clinical_domain="nutricao", evidence_level="GUIDELINE_CONSENSUS",
        section_path="s", raw_text=texto, contextualized_text=texto, populacao=populacao)


def test_permitido_e_filtro_mantem_a_ordem_e_cortam_em_top_k():
    assert permitido(["geral"], set()) and permitido(["diabetes"], {"diabetes"})
    assert not permitido(["gestacao_lactacao"], set()) and not permitido(["diabetes"], {"idosos"})
    itens = [RetrievedChunk(chunk=_chunk(i, f"t{i}", p))
             for i, p in enumerate([["gestacao_lactacao"], ["geral"], ["diabetes"], ["geral"], ["geral"]], 1)]
    mantidos, removidos = filtrar_por_populacao(itens, set(), top_k=2)
    assert [m.chunk.chunk_id for m in mantidos] == ["fonte-p002-01", "fonte-p004-01"]
    assert [r.chunk.chunk_id for r in removidos] == ["fonte-p001-01", "fonte-p003-01"]


# --- Subgrafo de Nutrição ------------------------------------------------------------------------------

SALMAO = [
    _chunk(1, "Durante a gestação, é recomendável aumentar a oferta de ômega 3 do salmão e da sardinha.",
           ["gestacao_lactacao"]),
    _chunk(2, "Peixes como salmão e sardinha são fontes de ômega 3 e podem fazer parte de uma alimentação variada.",
           ["geral"]),
    _chunk(3, "O consumo de salmão e de outros peixes deve ser variado, com preparações assadas ou cozidas.",
           ["geral"]),
]


def _consultor(chunks, filtro_populacao=True):
    from src.agent.consultant_baseline import NutritionConsultantBaseline
    from src.retrieval.hybrid_retriever import HybridRetriever

    consultor = NutritionConsultantBaseline(chunks=chunks, enable_ollama=False, enable_taco_tool=False,
                                            filtro_populacao=filtro_populacao)
    consultor.retriever = HybridRetriever(chunks, use_vector_store=False, vector_mode="legacy_lsa")
    consultor.graph_engine = None
    return consultor


def _ids(resposta):
    return {r.chunk.chunk_id for r in resposta.retrieved_chunks}


def test_pergunta_geral_nao_recebe_o_trecho_de_gestacao():
    resposta = _consultor(SALMAO).responder("posso comer salmão todo dia?", 4, [], [])
    assert "fonte-p001-01" not in _ids(resposta) and _ids(resposta)


def test_gestante_recebe_o_trecho_de_gestacao_pela_pergunta_ou_pelo_fato():
    from src.orquestrador.fatos import CATEGORIA_CONDICAO_SAUDE, FatoDoUsuario

    pela_pergunta = _consultor(SALMAO).responder("estou grávida, posso comer salmão?", 4, [], [])
    assert "fonte-p001-01" in _ids(pela_pergunta)
    fato = FatoDoUsuario(id=1, categoria=CATEGORIA_CONDICAO_SAUDE, area="nutricao", texto="Está grávida de 20 semanas",
                         conversa_id="c1", valido_desde="2026-12-10")
    pelo_fato = _consultor(SALMAO).responder("posso comer salmão?", 4, [], [], fatos=[fato])
    assert "fonte-p001-01" in _ids(pelo_fato)


def test_so_trechos_de_outra_populacao_vira_lacuna():
    from src.rag.relevancia import mensagem_lacuna

    resposta = _consultor(SALMAO[:1]).responder("posso comer salmão todo dia?", 4, [], [])
    assert resposta.abstencao and resposta.retrieved_chunks == []
    assert resposta.evidence_summary == mensagem_lacuna("nutricao")


def test_sem_a_flag_o_fluxo_e_o_de_antes():
    resposta = _consultor(SALMAO, filtro_populacao=False).responder("posso comer salmão todo dia?", 4, [], [])
    assert "fonte-p001-01" in _ids(resposta)


def test_filtro_fica_desligado_por_padrao_e_fora_de_nutricao(monkeypatch):
    from src.agents.fisica.consultor import ConsultorSaudeFisica

    assert not _consultor(SALMAO, filtro_populacao=None).filtro_populacao
    monkeypatch.setattr("src.agent.consultant_baseline.FILTRO_POPULACAO_NUTRICAO", True)
    assert _consultor(SALMAO, filtro_populacao=None).filtro_populacao
    assert not ConsultorSaudeFisica(chunks=SALMAO, enable_ollama=False).filtro_populacao


# --- Medição (src/evaluation/populacao.py) ------------------------------------------------------------

def test_dividir_estratifica_pelo_tipo():
    from src.evaluation import populacao as m

    brutos = [{"id": f"N{i:02d}", "tipo": t, "pergunta": f"p{i}", "fato": None, "populacao": []}
              for i, t in enumerate(["geral"] * 4 + ["populacao_na_pergunta"] * 2 + ["populacao_no_fato"] * 2, 1)]
    a = m.dividir(brutos)
    assert a == m.dividir(brutos)
    for split in ("dev", "test"):
        assert [c["tipo"] for c in a[split]].count("geral") == 2


def test_metricas_e_precisao_dos_rotulos():
    from src.evaluation import populacao as m

    gabarito = {"g": ["geral"], "gest": ["gestacao_lactacao"], "dia": ["diabetes"], "erro": ["geral"]}
    linhas = [
        {"id": "C1", "tipo": "geral", "populacao": [], "base": ["g", "gest"], "filtro": ["g"]},
        {"id": "C2", "tipo": "populacao_na_pergunta", "populacao": ["diabetes"], "base": ["dia"], "filtro": ["dia"]},
        {"id": "C3", "tipo": "geral", "populacao": [], "base": ["g"], "filtro": []},
    ]
    base, filtro = m.metricas(linhas, "base", gabarito), m.metricas(linhas, "filtro", gabarito)
    assert base["A_casos"] == ["C1"] and filtro["A_casos"] == []
    assert base["B_casos"] == filtro["B_casos"] == ["C2"]
    assert filtro["C_casos"] == ["C3"]
    trechos = {"g": {"populacao": ["geral"]}, "gest": {"populacao": ["gestacao_lactacao"]},
               "dia": {"populacao": ["geral"]}, "erro": {"populacao": ["idosos"]}}
    r = m.precisao_dos_rotulos(trechos, gabarito)
    assert (r["marcados_pelo_pipeline"], r["certos"]) == (2, 1)
    assert (r["especificos_na_referencia"], r["cobertos_pelo_pipeline"]) == (2, 1)
