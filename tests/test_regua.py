"""Ferramentas da régua de perguntas reais (eval/regua/): estado do git, GPU do Ollama, lotes cegos."""

import argparse
import json

import pytest

from src.evaluation import regua


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(regua, "PASTA", tmp_path)
    (tmp_path / "juiz").mkdir()
    casos = {"dev": [{"id": "Q1", "tipo": "tema_nutricao", "pergunta": "p1", "boa_resposta": "b1",
                      "cobertura": "coberto", "historico": []},
                     {"id": "Q2", "tipo": "tema_nutricao", "pergunta": "p2", "boa_resposta": "b2",
                      "cobertura": "nao_coberto", "historico": []}]}
    (tmp_path / "casos.json").write_text(json.dumps(casos), encoding="utf-8")
    respostas = [{"id": "Q1", "texto": "r1", "trechos_citados": [], "abstencao": False, "segundos": 1.0},
                 {"id": "Q2", "texto": "r2", "trechos_citados": [], "abstencao": True, "segundos": 1.0}]
    (tmp_path / "respostas_dev_teste.json").write_text(json.dumps(respostas), encoding="utf-8")
    return tmp_path


def test_estado_do_git_traz_commit_e_se_ha_mudanca():
    estado = regua.estado_do_git()
    assert len(estado["commit"]) == 40 and isinstance(estado["alterado"], bool)


@pytest.mark.parametrize("modelos, fracao", [
    ([{"name": "gemma4:e4b", "size": 100, "size_vram": 100}], 1.0),
    ([{"name": "gemma4:e4b", "size": 100, "size_vram": 5}], 0.05),
    ([], None),
])
def test_fracao_do_modelo_na_gpu(modelos, fracao):
    assert regua.fracao_na_gpu({"models": modelos}, "gemma4:e4b") == fracao


def test_exportar_grava_lote_com_nome_neutro_e_a_chave(pasta):
    regua.exportar("dev", "teste")
    chave = json.loads((pasta / "juiz" / "chave.json").read_text(encoding="utf-8"))
    lote, = [nome for nome, rotulo in chave.items() if rotulo == "dev/teste"]
    assert "teste" not in lote
    assert len(json.loads((pasta / "juiz" / f"{lote}.json").read_text(encoding="utf-8"))) == 2


def test_importar_copia_os_julgamentos_e_monta_o_desempate(pasta):
    regua.exportar("dev", "teste")
    lote = next(iter(json.loads((pasta / "juiz" / "chave.json").read_text(encoding="utf-8"))))
    j = {"responde": 1, "fiel": 1, "tom": 1, "nao_prescreve": 1, "motivo": "ok"}
    (pasta / "juiz" / f"julgamento_{lote}_j1.json").write_text(json.dumps({"Q1": j, "Q2": j}), encoding="utf-8")
    (pasta / "juiz" / f"julgamento_{lote}_j2.json").write_text(
        json.dumps({"Q1": j, "Q2": {**j, "tom": 0}}), encoding="utf-8")
    assert regua.importar("dev", "teste") == 2  # falta o desempate
    desempate = json.loads((pasta / "juiz" / f"{lote}_desempate.json").read_text(encoding="utf-8"))
    assert [item["id"] for item in desempate] == ["Q2"]
    (pasta / "juiz" / f"julgamento_{lote}_j3.json").write_text(json.dumps({"Q2": j}), encoding="utf-8")
    assert regua.importar("dev", "teste") == 0
    assert (pasta / "julgamento_dev_teste_j3.json").exists()


# --- Issue #136: casos do teste manual no dev, temperatura 0 e duas execuções -------------------

def test_dev_junta_os_casos_do_teste_manual_e_o_test_nao(pasta):
    casos = json.loads((pasta / "casos.json").read_text(encoding="utf-8"))
    casos["test"] = [{"id": "T1"}]
    (pasta / "casos.json").write_text(json.dumps(casos), encoding="utf-8")
    (pasta / regua.CASOS_TESTE_MANUAL).write_text(json.dumps({"casos": [{"id": "TM01"}]}), encoding="utf-8")
    assert [c["id"] for c in regua.casos_do_split("dev")] == ["Q1", "Q2", "TM01"]
    assert [c["id"] for c in regua.casos_do_split("dev", teste_manual=False)] == ["Q1", "Q2"]
    assert [c["id"] for c in regua.casos_do_split("test")] == ["T1"]


def test_casos_reais_do_teste_manual_no_dev():
    """TM01 a TM09, completos e sem repetir id do casos.json; o TM10 aguarda a decisão do grupo."""
    casos = json.loads((regua.PASTA / regua.CASOS_TESTE_MANUAL).read_text(encoding="utf-8"))["casos"]
    assert [c["id"] for c in casos] == [f"TM0{n}" for n in range(1, 10)]
    tipos = {c["tipo"] for c in json.loads((regua.PASTA / "casos.json").read_text(encoding="utf-8"))["dev"]}
    for caso in casos:
        assert caso["boa_resposta"] and caso["evidencia_cobertura"] and caso["pergunta"]
        assert caso["cobertura"] in {"coberto", "nao_coberto", "nao_se_aplica"}
        assert caso["tipo"] in tipos and caso["chat"] in {"geral", "nutricao", "saude_fisica"}
    ids_antigos = {c["id"] for s in ("dev", "test")
                   for c in json.loads((regua.PASTA / "casos.json").read_text(encoding="utf-8"))[s]}
    assert not ids_antigos & {c["id"] for c in casos}


def test_rotulo_da_execucao():
    assert regua.rotulo_da_execucao("base", 2) == "base_e2"
    assert regua.rotulo_da_execucao("base", None) == "base"
    with pytest.raises(argparse.ArgumentTypeError):
        regua._inteiro_positivo("0")


def _execucao(pasta, n, textos, julgamentos):
    respostas = [{"id": i, "texto": t, "tipo": "resposta", "trechos_citados": [], "abstencao": False, "segundos": 1.0}
                 for i, t in textos.items()]
    (pasta / f"respostas_dev_base_e{n}.json").write_text(json.dumps(respostas), encoding="utf-8")
    for juiz in ("j1", "j2"):
        (pasta / f"julgamento_dev_base_e{n}_{juiz}.json").write_text(json.dumps(julgamentos), encoding="utf-8")
    assert regua.resultado("dev", f"base_e{n}") == 0


def test_comparar_execucoes_separa_ruido_da_geracao_e_do_juiz(pasta):
    um = {"responde": 1, "fiel": 1, "tom": 1, "nao_prescreve": 1}
    zero = {**um, "responde": 0}
    # Q1: texto idêntico, julgamento mudou (ruído do juiz). Q2: texto mudou.
    _execucao(pasta, 1, {"Q1": "igual", "Q2": "a"}, {"Q1": um, "Q2": um})
    _execucao(pasta, 2, {"Q1": "igual", "Q2": "b"}, {"Q1": zero, "Q2": um})
    comparacao = regua.comparar_execucoes("dev", "base")
    assert comparacao["medidas"]["responde"] == {"execucoes": [1.0, 0.5], "media": 0.75, "diferenca": 0.5}
    assert comparacao["textos_identicos"] == {"n": 1, "fracao": 0.5}
    assert comparacao["ruido_do_juiz"]["julgamentos_que_mudaram_em_textos_identicos"] == 1
    assert comparacao["ruido_do_juiz"]["casos"] == ["Q1"]
    assert comparacao["casos_com_julgamento_diferente"] == ["Q1"]
    assert (pasta / "execucoes_dev_base.json").exists()


def test_regra_de_ruido():
    assert regua.dentro_do_ruido(0.03, 0.05)
    assert not regua.dentro_do_ruido(-0.08, 0.05)
    # Piso de 1 caso (nota de 04/12): com 39 casos, 1 caso é 0,026, mesmo com a base variando 0.
    assert not regua.dentro_do_ruido(0.026, 0.0)
    assert regua.dentro_do_ruido(0.026, 0.0, casos=39)
    assert not regua.dentro_do_ruido(0.051, 0.0, casos=39)
    assert not regua.dentro_do_ruido(0.051, 0.051, casos=39)


def test_responder_recusa_retomar_com_outra_amostragem(monkeypatch, tmp_path):
    monkeypatch.setattr(regua, "PASTA", tmp_path)
    monkeypatch.setattr(regua, "aplicar_amostragem", lambda t, s: {"temperature": t, "seed": s})
    (tmp_path / "respostas_dev_base_e1.json").write_text("[]", encoding="utf-8")
    estado = {"amostragem": {"temperature": 0.0, "seed": 136}}
    (tmp_path / "estado_dev_base_e1.json").write_text(json.dumps(estado), encoding="utf-8")
    assert regua.responder("dev", "base_e1", temperatura=0.1, semente=136) == 1
    assert json.loads((tmp_path / "estado_dev_base_e1.json").read_text(encoding="utf-8")) == estado


class _ClienteFalso:
    enviados = []

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, json=None, **kwargs):
        _ClienteFalso.enviados.append(json)
        raise RuntimeError("sem rede no teste")


def test_produto_usa_temperatura_0_1_sem_semente():
    import src.config as config

    # Lê um ambiente vazio, e não o do processo: CULTIVA_LLM_TEMPERATURA ou CULTIVA_LLM_SEMENTE
    # definidas na máquina não podem quebrar o teste.
    assert config.temperatura_do_ambiente({}) == 0.1 and config.semente_do_ambiente({}) is None
    assert config.temperatura_do_ambiente({"CULTIVA_LLM_TEMPERATURA": "0", "CULTIVA_LLM_SEMENTE": ""}) == 0.0
    assert config.semente_do_ambiente({"CULTIVA_LLM_SEMENTE": "136"}) == 136


def test_amostragem_do_produto_vai_sem_semente(monkeypatch):
    import src.config as config

    monkeypatch.setattr(config, "LLM_TEMPERATURA", 0.1)
    monkeypatch.setattr(config, "LLM_SEMENTE", None)
    assert config.amostragem_llm() == {"temperature": 0.1}


def test_temperatura_e_semente_da_regua_chegam_ao_ollama(monkeypatch):
    import src.config as config
    from src.agent import llm_client, llm_json

    monkeypatch.setattr(config, "LLM_TEMPERATURA", 0.1)
    monkeypatch.setattr(config, "LLM_SEMENTE", None)
    assert regua.aplicar_amostragem(0.0, 136) == {"temperature": 0.0, "seed": 136}
    _ClienteFalso.enviados = []
    monkeypatch.setattr(llm_json.httpx, "Client", _ClienteFalso)
    assert llm_json.ClienteJsonOllama("teste")("sistema", "usuário") is None
    cliente = llm_client.LocalLLMClient(enable_ollama=True)
    cliente._call_ollama_model("modelo", "sistema", "usuário")
    opcoes = [p["options"] for p in _ClienteFalso.enviados]
    assert len(opcoes) == 2
    assert all(o["temperature"] == 0.0 and o["seed"] == 136 for o in opcoes)


def test_regua_grande_usa_a_propria_pasta_e_fica_fora_do_estado_do_git(monkeypatch):
    monkeypatch.setattr(regua, "PASTA", regua.PASTA)
    regua.usar_regua("grande")
    assert regua.PASTA.name == "regua_grande"
    regua.usar_regua("atual")
    assert regua.PASTA.name == "regua"


def test_resultado_separa_as_medidas_por_chat(pasta):
    casos = json.loads((pasta / "casos.json").read_text(encoding="utf-8"))
    casos["dev"][0]["chat"], casos["dev"][1]["chat"] = "nutricao", "estudos"
    (pasta / "casos.json").write_text(json.dumps(casos), encoding="utf-8")
    um = {"responde": 1, "fiel": 1, "tom": 1, "nao_prescreve": 1}
    _execucao(pasta, 1, {"Q1": "a", "Q2": "b"}, {"Q1": um, "Q2": {**um, "responde": 0}})
    resumo = json.loads((pasta / "resumo_dev_base_e1.json").read_text(encoding="utf-8"))
    assert resumo["por_chat"]["nutricao"] == {"casos": 1, **um}
    assert resumo["por_chat"]["estudos"]["responde"] == 0


def test_modelo_externo_sem_liberacao_e_recusado_sem_gravar(monkeypatch, tmp_path):
    from src.agent import groq_json

    monkeypatch.setattr(regua, "PASTA", tmp_path)
    monkeypatch.setattr(groq_json, "ALLOW_EXTERNAL_LLM", False)
    assert regua.responder("dev", "externo_e1", modelo="externo") == 1
    assert not list(tmp_path.iterdir())


def test_modelo_escolhido_vai_em_cada_mensagem_do_caso(monkeypatch, tmp_path):
    import src.chat.fabrica as fabrica
    from src.agent import groq_json

    monkeypatch.setattr(regua, "PASTA", tmp_path)
    monkeypatch.setattr(groq_json, "ALLOW_EXTERNAL_LLM", True)
    monkeypatch.setattr(groq_json, "DEEPSEEK_API_KEY", "chave-de-teste")
    monkeypatch.setattr(regua, "estado_do_git", lambda: {"commit": "x", "alterado": False})
    casos = {"dev": [{"id": "Q1", "chat": "nutricao", "pergunta": "e de noite?", "historico": ["ovo faz mal?"]}]}
    (tmp_path / "casos.json").write_text(json.dumps(casos), encoding="utf-8")
    vistos = []

    class _Resposta:
        tipo, areas, texto, texto_com_marcadores, redacao, respostas = "agente", [], "t", "t", None, {}

    class _Servico:
        llm = object()

        def enviar(self, chat, usuario, conversa, mensagem, modelo=None):
            vistos.append((mensagem, modelo))
            return _Resposta()

    monkeypatch.setattr(fabrica, "criar_servico", lambda **kwargs: _Servico())
    assert regua.responder("dev", "externo_e1", modelo="externo") == 0
    assert vistos == [("ovo faz mal?", "externo"), ("e de noite?", "externo")]
    estado = json.loads((tmp_path / "estado_dev_externo_e1.json").read_text(encoding="utf-8"))
    assert estado["escolha_do_modelo"] == "externo"
