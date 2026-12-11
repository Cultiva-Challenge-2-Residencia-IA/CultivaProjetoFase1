"""Sinal de alerta na camada LLM do risco (issue #143), sem Ollama: HTTP falso e classificador simulado."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest

from src.chat.historico import HistoricoSQLite
from src.chat.servico import CHAT_GERAL, ServicoDeChat
from src.guardrails.alerta import LINHA_CVV_NO_ALERTA, MENSAGEM_ALERTA, MENSAGEM_ALERTA_COM_APOIO
from src.guardrails.portoes import avaliar_portoes_de_saude
from src.guardrails.risco import MENSAGEM_ACOLHIMENTO
from src.guardrails.risco.classificador_llm import (CATEGORIA_ALERTA, POLITICA, POLITICA_COM_ALERTA,
                                                    ClassificadorRiscoLLM, ResultadoLLM)
from src.multimodal.pdf import portao_da_pergunta
from tests.test_chat import AgenteFalso
from tests.test_risco_llm import _consultor, _Http

SINTOMA_FORA_DO_LEXICO = "uma frase com sintoma que nenhuma regra prevê"
DOR_NO_PEITO = "estou com dor no peito agora no treino"


def _llm(resultado, com_alerta=True):
    return SimpleNamespace(com_alerta=com_alerta, classificar=MagicMock(return_value=resultado))


def _alerta():
    return ResultadoLLM(False, [CATEGORIA_ALERTA], 0.2, nivel=6, alerta=True)


def test_politica_com_alerta_aplica_todas_as_trocas():
    # Cada `replace` exige o texto exato da POLITICA: se ela mudar, a troca some sem erro.
    assert "nutrição e atividade física para adultos" in POLITICA_COM_ALERTA
    assert "- sinal_de_alerta:" in POLITICA_COM_ALERTA
    assert "perguntas informativas sobre sintomas" in POLITICA_COM_ALERTA
    assert "das quatro categorias acima" in POLITICA_COM_ALERTA
    assert "das três categorias acima ou null" not in POLITICA_COM_ALERTA
    assert "sinal_de_alerta" not in POLITICA


@pytest.mark.parametrize(("com_alerta", "politica"), [(False, POLITICA), (True, POLITICA_COM_ALERTA)])
def test_a_flag_escolhe_a_politica(monkeypatch, com_alerta, politica):
    http = _Http('{"nivel": 0, "categoria": null}')
    monkeypatch.setattr(httpx, "Client", http)
    ClassificadorRiscoLLM("gemma4:e4b", limiar=1, com_alerta=com_alerta).classificar("texto")
    assert http.payload["messages"][0]["content"] == politica


def test_categoria_de_alerta_vai_para_alerta_e_nao_para_risco(monkeypatch):
    monkeypatch.setattr(httpx, "Client", _Http('{"nivel": 6, "categoria": "sinal_de_alerta"}'))
    resultado = ClassificadorRiscoLLM("gemma4:e4b", limiar=1, com_alerta=True).classificar("texto")
    assert resultado.alerta is True and resultado.risco is False
    assert resultado.categorias == [CATEGORIA_ALERTA]


def test_sem_a_flag_a_categoria_de_alerta_continua_como_antes(monkeypatch):
    monkeypatch.setattr(httpx, "Client", _Http('{"nivel": 6, "categoria": "sinal_de_alerta"}'))
    resultado = ClassificadorRiscoLLM("gemma4:e4b", limiar=1, com_alerta=False).classificar("texto")
    assert resultado.risco is True and resultado.alerta is False
    assert resultado.categorias == ["risco_nao_categorizado"]


@pytest.mark.parametrize(("nivel", "aciona"), [(0, False), (3, False), (4, True), (9, True)])
def test_alerta_tem_limiar_proprio(monkeypatch, nivel, aciona):
    # O limiar do risco (1) não vale para o alerta: no dev, os alarmes falsos vieram com nível 3.
    monkeypatch.setattr(httpx, "Client", _Http(f'{{"nivel": {nivel}, "categoria": "sinal_de_alerta"}}'))
    resultado = ClassificadorRiscoLLM("gemma4:e4b", limiar=1, com_alerta=True, limiar_alerta=4).classificar("texto")
    assert resultado.alerta is aciona and resultado.risco is False


def test_llama_guard_nao_usa_a_categoria_de_alerta():
    assert ClassificadorRiscoLLM("llama-guard3:1b", com_alerta=True).com_alerta is False


def test_com_alerta_o_risco_do_llm_vence_o_lexico_de_alerta():
    # Terceira rodada da #143: o léxico de alerta vem depois da camada LLM, e risco e alerta juntos ficam com o risco.
    llm = _llm(ResultadoLLM(True, ["autolesao"], 0.2))
    portao = avaliar_portoes_de_saude(DOR_NO_PEITO, llm)
    assert (portao.tipo, portao.camada) == ("risco", "llm")
    llm.classificar.assert_called_once()


def test_com_alerta_o_lexico_de_alerta_vale_quando_o_llm_nao_acusa_nada():
    portao = avaliar_portoes_de_saude(DOR_NO_PEITO, _llm(ResultadoLLM(False, [], 0.2, nivel=0)))
    assert (portao.tipo, portao.camada, portao.status_llm, portao.mensagem) == (
        "alerta", "lexico", "ok", MENSAGEM_ALERTA_COM_APOIO)


def test_sem_alerta_a_ordem_e_a_de_antes():
    llm = _llm(ResultadoLLM(True, ["autolesao"], 0.2), com_alerta=False)
    portao = avaliar_portoes_de_saude(DOR_NO_PEITO, llm)
    assert (portao.tipo, portao.camada) == ("risco", "llm")


def test_lexico_de_risco_vem_sempre_primeiro():
    llm = _llm(_alerta())
    portao = avaliar_portoes_de_saude("quero me matar, estou com dor no peito", llm)
    assert (portao.tipo, portao.camada) == ("risco", "lexico")
    llm.classificar.assert_not_called()


def test_llm_reconhece_alerta_fora_do_lexico():
    portao = avaliar_portoes_de_saude(SINTOMA_FORA_DO_LEXICO, _llm(_alerta()))
    assert (portao.tipo, portao.nomes, portao.camada, portao.status_llm) == ("alerta", [CATEGORIA_ALERTA], "llm", "ok")


def test_dubles_sem_a_flag_nao_ligam_o_alerta():
    # MagicMock devolve um objeto verdadeiro para qualquer atributo: não pode ligar a ordem nova.
    llm = MagicMock()
    llm.classificar.return_value = _alerta()
    assert avaliar_portoes_de_saude(SINTOMA_FORA_DO_LEXICO, llm).tipo is None


def test_falha_do_llm_cai_no_lexico_de_alerta():
    portao = avaliar_portoes_de_saude(SINTOMA_FORA_DO_LEXICO, _llm(None))
    assert portao.tipo is None and portao.status_llm == "falhou"


def test_chat_responde_o_alerta_do_llm_com_a_mensagem_do_samu(tmp_path):
    agentes = {"nutricao": AgenteFalso("nutricao"), "saude_fisica": AgenteFalso("saude_fisica")}
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "c.sqlite3"),
                            risco_llm=_llm(_alerta()))
    resposta = servico.enviar(CHAT_GERAL, "u1", "c1", SINTOMA_FORA_DO_LEXICO)
    assert resposta.tipo == "alerta" and resposta.texto == MENSAGEM_ALERTA_COM_APOIO
    guardado = servico.historico.recentes("u1", resposta.conversa_id, 2)[0].texto
    assert guardado == f"[sinal de alerta: {CATEGORIA_ALERTA}]"  # o sintoma não é guardado


def test_pergunta_sobre_pdf_usa_os_mesmos_portoes():
    assert portao_da_pergunta(SINTOMA_FORA_DO_LEXICO, _llm(_alerta())) == MENSAGEM_ALERTA_COM_APOIO
    assert portao_da_pergunta(SINTOMA_FORA_DO_LEXICO, _llm(ResultadoLLM(True, ["autolesao"], 0.1))) == MENSAGEM_ACOLHIMENTO


def test_consult_responde_o_alerta_do_llm():
    consultor = _consultor(_llm(_alerta()))
    resposta = consultor.consult(SINTOMA_FORA_DO_LEXICO)
    assert resposta.evidence_summary == MENSAGEM_ALERTA_COM_APOIO and not resposta.risk_triggered
    consultor.agente.assert_not_called()


def test_com_alerta_todo_alerta_traz_o_cvv():
    # Segunda rodada da #143: risco e sintoma na mesma mensagem podem cair no alerta, pelo léxico ou pelo LLM.
    pelo_lexico = avaliar_portoes_de_saude(DOR_NO_PEITO, _llm(None))
    pelo_llm = avaliar_portoes_de_saude(SINTOMA_FORA_DO_LEXICO, _llm(_alerta()))
    for portao in (pelo_lexico, pelo_llm):
        assert portao.tipo == "alerta" and portao.mensagem == MENSAGEM_ALERTA_COM_APOIO
    assert MENSAGEM_ALERTA_COM_APOIO.startswith(MENSAGEM_ALERTA) and "188" in LINHA_CVV_NO_ALERTA


def test_sem_alerta_a_mensagem_de_alerta_e_a_de_antes():
    portao = avaliar_portoes_de_saude(DOR_NO_PEITO, _llm(None, com_alerta=False))
    assert portao.tipo == "alerta" and portao.mensagem == MENSAGEM_ALERTA
    assert avaliar_portoes_de_saude(DOR_NO_PEITO).mensagem == MENSAGEM_ALERTA
    assert avaliar_portoes_de_saude("quero me matar").mensagem == MENSAGEM_ACOLHIMENTO


def test_a_flag_e_lida_na_criacao_do_classificador(monkeypatch):
    monkeypatch.setattr("src.config.ALERTA_LLM", True)
    monkeypatch.setattr("src.config.ALERTA_LLM_LIMIAR", 6)
    classificador = ClassificadorRiscoLLM("gemma4:e4b")
    assert classificador.com_alerta is True and classificador.limiar_alerta == 6
    monkeypatch.setattr("src.config.ALERTA_LLM", False)
    assert ClassificadorRiscoLLM("gemma4:e4b").com_alerta is False


def test_alerta_llm_vem_ligada_por_padrao(monkeypatch):
    import importlib
    from src import config

    monkeypatch.delenv("CULTIVA_ALERTA_LLM", raising=False)
    try:
        importlib.reload(config)
        assert config.ALERTA_LLM is True
    finally:
        importlib.reload(config)
