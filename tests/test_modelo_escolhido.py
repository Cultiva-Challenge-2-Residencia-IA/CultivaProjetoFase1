"""Modelo escolhido no App: só "externo" envia para fora, ao DeepSeek."""

import pytest

from src.agent import deepseek
from src.agent.contexto_externo import ESCOLHEU_EXTERNO
from src.agent.estado_ollama import ollama_fora
from src.chat.historico import HistoricoSQLite
from src.chat.servico import ServicoDeChat


@pytest.fixture
def chave(monkeypatch):
    monkeypatch.setattr(deepseek, "ALLOW_EXTERNAL_LLM", True)
    monkeypatch.setattr(deepseek, "DEEPSEEK_API_KEY", "chave-deepseek")


def _vistos(tmp_path, **pedido):
    servico = ServicoDeChat(agentes={}, historico=HistoricoSQLite(tmp_path / "c.sqlite3"), exigir_llm=True)
    vistos = {}

    def _enviar(*args, **kwargs):
        vistos.update(externo=deepseek.usar_deepseek(), historico=servico._limites_do_historico(),
                      ollama_fora=ESCOLHEU_EXTERNO.get() and ollama_fora("http://127.0.0.1:1"))

    servico._enviar = _enviar
    servico.enviar("nutricao", "u1", "c1", "oi", **pedido)
    return vistos


def test_externo_vai_direto_ao_deepseek_com_mais_historico(tmp_path, chave):
    vistos = _vistos(tmp_path, modelo="externo")
    assert vistos["externo"] and vistos["ollama_fora"]
    assert vistos["historico"] == (40, 8000)
    assert not ESCOLHEU_EXTERNO.get()


@pytest.mark.parametrize("pedido", [{}, {"modelo": "cultiva"}])
def test_sem_a_escolha_nada_sai(tmp_path, chave, pedido):
    vistos = _vistos(tmp_path, **pedido)
    assert vistos["externo"] is False and vistos["historico"] == (20, 2500)


def test_sem_a_chave_a_escolha_fica_indisponivel(monkeypatch, chave):
    monkeypatch.setattr(deepseek, "DEEPSEEK_API_KEY", "")
    assert not deepseek.modelo_externo_escolhivel()
    marca = ESCOLHEU_EXTERNO.set(True)
    try:
        assert not deepseek.usar_deepseek()
    finally:
        ESCOLHEU_EXTERNO.reset(marca)
