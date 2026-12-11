"""Modelo escolhido no App: "cultiva" não envia nada para fora e "externo" usa o provedor escolhido (DeepSeek)."""

import pytest

from src.agent import groq_json
from src.agent.contexto_externo import ESCOLHEU_EXTERNO, EXTERNO_PERMITIDO
from src.agent.estado_ollama import ollama_fora
from src.chat.historico import HistoricoSQLite
from src.chat.servico import ServicoDeChat


@pytest.fixture
def chaves(monkeypatch):
    monkeypatch.setattr(groq_json, "ALLOW_EXTERNAL_LLM", True)
    monkeypatch.setattr(groq_json, "GROQ_API_KEY", "chave-groq")
    monkeypatch.setattr(groq_json, "DEEPSEEK_API_KEY", "chave-deepseek")


def _vistos(tmp_path, **pedido):
    servico = ServicoDeChat(agentes={}, historico=HistoricoSQLite(tmp_path / "c.sqlite3"), exigir_llm=True)
    vistos = {}

    def _enviar(*args, **kwargs):
        cliente = groq_json.ClienteJsonGroq()
        vistos.update(externo=EXTERNO_PERMITIDO.get(), base=cliente.base_url, chave=cliente.api_key,
                      ollama_fora=ollama_fora("http://127.0.0.1:1"), historico=servico._limites_do_historico())

    servico._enviar = _enviar
    servico.enviar("nutricao", "u1", "c1", "oi", **pedido)
    return vistos


def test_externo_vai_direto_ao_deepseek_com_mais_historico(tmp_path, chaves):
    vistos = _vistos(tmp_path, modelo="externo")
    assert vistos["externo"] and vistos["ollama_fora"]
    assert vistos["chave"] == "chave-deepseek" and "deepseek" in vistos["base"]
    assert vistos["historico"] == (40, 8000)
    assert not ESCOLHEU_EXTERNO.get()


def test_cultiva_nao_envia_para_fora_mesmo_com_permitir_externo(tmp_path, chaves):
    assert _vistos(tmp_path, modelo="cultiva", permitir_externo=True)["externo"] is False


def test_sem_o_campo_a_reserva_continua_no_groq(tmp_path, chaves):
    vistos = _vistos(tmp_path, permitir_externo=True)
    assert vistos["chave"] == "chave-groq" and "groq.com" in vistos["base"]
    assert vistos["historico"] == (20, 2500)


def test_sem_a_chave_do_deepseek_a_escolha_fica_indisponivel(monkeypatch, chaves):
    monkeypatch.setattr(groq_json, "DEEPSEEK_API_KEY", "")
    assert not groq_json.modelo_externo_escolhivel()
    marca = ESCOLHEU_EXTERNO.set(True)
    try:
        assert not groq_json.externo_liberado()
    finally:
        ESCOLHEU_EXTERNO.reset(marca)


def test_raciocinio_desligado_so_no_deepseek():
    assert groq_json.sem_raciocinio("https://api.deepseek.com") == {"thinking": {"type": "disabled"}}
    assert groq_json.sem_raciocinio("https://api.groq.com/openai/v1") == {}
