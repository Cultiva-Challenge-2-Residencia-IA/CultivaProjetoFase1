"""Medição entre modelos: conjuntos próprios na régua, perfil por caso e o DeepSeek no lugar do gemma."""

import json

import pytest

from src.chat.historico import HistoricoSQLite
from src.chat.servico import ServicoDeChat
from src.evaluation import projetor, regua
from src.retrieval import reranker_cruzado, vector_store


def test_conjunto_proprio_vem_do_arquivo_do_split(tmp_path, monkeypatch):
    (tmp_path / "casos_comparacao.json").write_text(json.dumps({"casos": [{"id": "E001"}]}), encoding="utf-8")
    monkeypatch.setattr(regua, "PASTA", tmp_path)
    assert regua.casos_do_split("comparacao") == [{"id": "E001"}]


def test_cada_caso_com_perfil_recebe_so_os_seus_fatos(tmp_path):
    servico = ServicoDeChat(agentes={}, historico=HistoricoSQLite(tmp_path / "h.sqlite3"))
    regua.preparar_perfil(servico, {"saude": False, "fatos": [["restricao_alergia", "tem alergia a ovo"]]},
                          "regua-F1", "c1")
    regua.preparar_perfil(servico, {"saude": True, "fatos": [["condicao_saude", "diabetes"]]}, "regua-F2", "c2")
    assert [f.texto for f in servico.listar_fatos("regua-F1")] == ["tem alergia a ovo"]
    assert [f.texto for f in servico.listar_fatos("regua-F2")] == ["diabetes"]
    assert servico.consentimento("regua-F1") == (True, False)


def test_deepseek_e_recusado_com_o_ollama_no_ar(monkeypatch):
    import src.config as config
    from src.agent.llm_json import ClienteJsonOllama

    monkeypatch.setattr(config, "DEEPSEEK_API_KEY", "chave")
    monkeypatch.setattr(config, "ALLOW_EXTERNAL_LLM", True)
    monkeypatch.setattr(ClienteJsonOllama, "disponivel", lambda self: True)
    assert "OLLAMA_BASE_URL" in regua.conferir_deepseek()
    monkeypatch.setattr(ClienteJsonOllama, "disponivel", lambda self: False)
    assert regua.conferir_deepseek() is None
    monkeypatch.setattr(config, "DEEPSEEK_API_KEY", "")
    assert "DEEPSEEK_API_KEY" in regua.conferir_deepseek()


def test_selecao_pelo_deepseek_envia_com_o_modelo_externo(tmp_path, monkeypatch):
    vistos = []

    class ServicoFalso:
        def enviar(self, chat, usuario, conversa, mensagem, **kwargs):
            vistos.append(kwargs.get("modelo"))

    monkeypatch.setattr(projetor, "_servico", lambda *a: ServicoFalso())
    monkeypatch.setattr(projetor, "_preparar", lambda *a, **k: {})
    monkeypatch.setattr(projetor, "_casos", lambda *a: [{"id": "D01", "chat": "nutricao", "mensagem": "oi",
                                                          "fatos": [], "relacionados": [], "aceitos": []}])
    monkeypatch.setattr(projetor, "_gravar", lambda *a, **k: None)
    projetor.selecao("dev2", None, "x", "deepseek")
    projetor.selecao("dev2", None, "x", "gemma")
    assert vistos == ["externo", None]


@pytest.mark.parametrize("na_gpu,primeiro", [(True, "CUDAExecutionProvider"), (False, "CPUExecutionProvider")])
def test_reranker_escolhe_a_placa_sem_depender_dos_embeddings(monkeypatch, na_gpu, primeiro):
    monkeypatch.setattr(vector_store, "EMBEDDINGS_GPU", not na_gpu)
    monkeypatch.setattr(vector_store, "EMBEDDINGS_GPU_ID", 0)
    provedor = vector_store.provedores_onnx(na_gpu=na_gpu)[0]
    assert (provedor[0] if isinstance(provedor, tuple) else provedor) == primeiro


def test_reranker_usa_a_chave_propria(monkeypatch):
    import fastembed.rerank.cross_encoder as ce

    recebidos = {}

    class CrossEncoderFalso:
        def __init__(self, model_name, **opcoes):
            recebidos.update(opcoes)

    monkeypatch.setattr(ce, "TextCrossEncoder", CrossEncoderFalso)
    monkeypatch.setattr(vector_store, "EMBEDDINGS_GPU", False)
    monkeypatch.setattr(reranker_cruzado, "RERANKER_GPU", True)
    monkeypatch.setattr(reranker_cruzado, "_MODELOS", {})
    reranker_cruzado._modelo("modelo-falso")
    assert recebidos["providers"][0][0] == "CUDAExecutionProvider"
