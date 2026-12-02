"""Experimento de contexto oráculo (issue #131): a troca da busca, sem Ollama."""

import json
from types import SimpleNamespace

from src.evaluation import oraculo, regua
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


def _gravar(pasta, nome, dados):
    (pasta / nome).write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def _julgado(responde):
    return {"responde": responde, "fiel": 1, "tom": 1, "nao_prescreve": 1}


def test_decompor_separa_erro_de_busca_de_erro_de_geracao(tmp_path, monkeypatch):
    pasta_regua, pasta_oraculo = tmp_path / "regua", tmp_path / "oraculo"
    pasta_regua.mkdir()
    pasta_oraculo.mkdir()
    monkeypatch.setattr(regua, "PASTA", pasta_regua)
    monkeypatch.setattr(oraculo, "PASTA", pasta_oraculo)
    casos = [{"id": "C1", "cobertura": "coberto"}, {"id": "C2", "cobertura": "coberto"},
             {"id": "C3", "cobertura": "coberto"}, {"id": "C4", "cobertura": "coberto"},
             {"id": "N1", "cobertura": "nao_coberto"}, {"id": "N2", "cobertura": "nao_coberto"}]
    _gravar(pasta_regua, "casos.json", {"dev": casos})
    # C4 não tem gabarito: sai da decomposição.
    _gravar(pasta_oraculo, "gabarito_dev.json",
            {"casos": {"C1": {"trechos": ["a", "b"]}, "C2": {"trechos": ["c"]}, "C3": {"trechos": ["d"]}}})
    # S erra C1 e C2; em O, C1 passa (busca) e C2 falha (geração); C3 acerta nas duas.
    responde = {"s": {"C1": 0, "C2": 0, "C3": 1, "C4": 0, "N1": 0, "N2": 0},
                "o": {"C1": 1, "C2": 0, "C3": 1, "C4": 0, "N1": 0, "N2": 0},
                "ol": {"C1": 1, "C2": 1, "C3": 1, "C4": 0, "N1": 0, "N2": 0}}
    for condicao, por_caso in responde.items():
        for juiz in ("j1", "j2"):
            _gravar(pasta_regua, f"julgamento_dev_oraculo_{condicao}_{juiz}.json",
                    {i: _julgado(v) for i, v in por_caso.items()})
        # Em O, o filtro tirou o Trecho "b" do C1 e o "c" do C2 antes da síntese.
        chegaram = {"C1": ["a"], "C2": [], "C3": ["d"]} if condicao == "o" else {}
        respostas = [{"id": c["id"], "abstencao": condicao == "o" and c["id"] == "N1",
                      "gabarito": {"C1": ["a", "b"], "C2": ["c"], "C3": ["d"]}.get(c["id"], []),
                      "trechos_que_chegaram_a_sintese": {"fisica": chegaram.get(c["id"], [])}} for c in casos]
        _gravar(pasta_regua, f"respostas_dev_oraculo_{condicao}.json", respostas)

    assert oraculo.decompor() == 0
    resultado = json.loads((pasta_oraculo / "resultado.json").read_text(encoding="utf-8"))
    assert resultado["cobertos_com_gabarito"] == 3 and resultado["cobertos_sem_gabarito"] == ["C4"]
    assert resultado["erros_de_s_nos_cobertos"] == ["C1", "C2"]
    assert resultado["erros_de_busca"] == ["C1"] and resultado["erros_de_geracao"] == ["C2"]
    assert resultado["responde_nos_cobertos"] == {"s": 0.333, "o": 0.667, "ol": 1.0}
    assert resultado["nao_sei_nos_nao_cobertos"] == {"s": 0.0, "o": 0.5}
    assert resultado["trechos_do_gabarito_que_nao_chegaram_a_sintese_em_o"] == {"C1": ["b"], "C2": ["c"]}
