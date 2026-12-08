"""ClienteJsonOllama com o Groq como reserva (reescrita, Sincronizador, avaliador etc. do chat): só com o
consentimento do pedido e o Groq liberado, e só depois de o Ollama falhar."""

import httpx
import pytest

import src.agent.groq_json as groq_json
import src.agent.llm_json as modulo
import src.agent.ollama_stream as ollama_stream
from src.agent.contexto_externo import EXTERNO_PERMITIDO
from src.agent.llm_json import ClienteJsonOllama


class GroqFalso:
    chamadas = []

    def __init__(self, **k):
        pass

    def __call__(self, sistema, usuario):
        GroqFalso.chamadas.append(usuario)
        return {"pergunta_completa": "Como incluir maçã na dieta?"}


@pytest.fixture(autouse=True)
def _ambiente(monkeypatch):
    GroqFalso.chamadas = []
    monkeypatch.setattr(modulo, "ClienteJsonGroq", GroqFalso)
    monkeypatch.setattr(groq_json, "externo_liberado", lambda: True)


@pytest.fixture
def consentido():
    marca = EXTERNO_PERMITIDO.set(True)
    yield
    EXTERNO_PERMITIDO.reset(marca)


def _ollama_fora(monkeypatch, chamadas=None):
    def chamar(*a, **k):
        if chamadas is not None:
            chamadas.append(1)
        raise httpx.ConnectError("sem rota")
    # A pausa fica em `chamar_ollama` (issue #207): o gancho é o envio, que vem logo abaixo dela.
    monkeypatch.setattr(ollama_stream, "_enviar", chamar)


def test_sem_consentimento_o_groq_nunca_e_chamado(monkeypatch):
    _ollama_fora(monkeypatch)
    assert ClienteJsonOllama("t")("sistema", "E maçã?") is None
    assert GroqFalso.chamadas == []


def test_com_consentimento_e_ollama_fora_usa_o_groq(monkeypatch, consentido):
    _ollama_fora(monkeypatch)
    assert ClienteJsonOllama("t")("sistema", "E maçã?") == {"pergunta_completa": "Como incluir maçã na dieta?"}
    assert GroqFalso.chamadas == ["E maçã?"]


def test_ollama_que_responde_vem_antes_do_groq(monkeypatch, consentido):
    monkeypatch.setattr(modulo, "chamar_ollama", lambda *a, **k: {"message": {"content": '{"ok": true}'}})
    assert ClienteJsonOllama("t")("sistema", "oi") == {"ok": True}
    assert GroqFalso.chamadas == []


def test_groq_nao_liberado_no_ambiente_nao_e_usado(monkeypatch, consentido):
    monkeypatch.setattr(groq_json, "externo_liberado", lambda: False)
    _ollama_fora(monkeypatch)
    assert ClienteJsonOllama("t")("sistema", "oi") is None and GroqFalso.chamadas == []


def test_depois_de_cair_o_ollama_fica_em_pausa_e_nao_espera_a_conexao_de_novo(monkeypatch):
    tentativas = []
    _ollama_fora(monkeypatch, tentativas)
    cliente = ClienteJsonOllama("t")
    assert cliente("s", "a") is None and cliente("s", "b") is None
    assert len(tentativas) == 1 and cliente.ultimo_erro == "ollama_em_pausa"
