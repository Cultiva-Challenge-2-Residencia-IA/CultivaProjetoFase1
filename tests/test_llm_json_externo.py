"""ClienteJsonOllama (reescrita, Sincronizador, avaliador etc. do chat): vai ao DeepSeek só quando a pessoa escolheu
o modelo externo, e só depois de o Ollama falhar."""

import httpx
import pytest

import src.agent.estado_ollama as estado
import src.agent.deepseek as deepseek
import src.agent.llm_json as modulo
from src.agent.contexto_externo import ESCOLHEU_EXTERNO
from src.agent.llm_json import ClienteJsonOllama


class ExternoFalso:
    chamadas = []

    def __init__(self, **k):
        pass

    def __call__(self, sistema, usuario):
        ExternoFalso.chamadas.append(usuario)
        return {"pergunta_completa": "Como incluir maçã na dieta?"}


@pytest.fixture(autouse=True)
def _ambiente(monkeypatch):
    ExternoFalso.chamadas = []
    monkeypatch.setattr(modulo, "ClienteJsonDeepSeek", ExternoFalso)
    monkeypatch.setattr(deepseek, "modelo_externo_escolhivel", lambda: True)


@pytest.fixture
def consentido():
    marca = ESCOLHEU_EXTERNO.set(True)
    yield
    ESCOLHEU_EXTERNO.reset(marca)


def _ollama_fora(monkeypatch, chamadas=None):
    def chamar(*a, **k):
        if chamadas is not None:
            chamadas.append(1)
        raise httpx.ConnectError("sem rota")
    monkeypatch.setattr(modulo, "chamar_ollama", chamar)


def test_sem_consentimento_o_deepseek_nunca_e_chamado(monkeypatch):
    _ollama_fora(monkeypatch)
    assert ClienteJsonOllama("t")("sistema", "E maçã?") is None
    assert ExternoFalso.chamadas == []


def test_com_consentimento_e_ollama_fora_usa_o_deepseek(monkeypatch, consentido):
    _ollama_fora(monkeypatch)
    assert ClienteJsonOllama("t")("sistema", "E maçã?") == {"pergunta_completa": "Como incluir maçã na dieta?"}
    assert ExternoFalso.chamadas == ["E maçã?"]


def test_ollama_que_responde_vem_antes_do_deepseek(monkeypatch, consentido):
    monkeypatch.setattr(modulo, "chamar_ollama", lambda *a, **k: {"message": {"content": '{"ok": true}'}})
    assert ClienteJsonOllama("t")("sistema", "oi") == {"ok": True}
    assert ExternoFalso.chamadas == []


def test_deepseek_nao_liberado_no_ambiente_nao_e_usado(monkeypatch, consentido):
    monkeypatch.setattr(deepseek, "modelo_externo_escolhivel", lambda: False)
    _ollama_fora(monkeypatch)
    assert ClienteJsonOllama("t")("sistema", "oi") is None and ExternoFalso.chamadas == []


def test_ollama_fora_na_mensagem_nao_e_tentado_de_novo_e_vai_ao_deepseek(monkeypatch, consentido):
    """Conferido uma vez; fora, nenhuma chamada da mensagem tenta o Ollama (issue #207)."""
    sondas, tentativas = [], []
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: sondas.append(1) or False)
    _ollama_fora(monkeypatch, tentativas)
    cliente = ClienteJsonOllama("t")
    with estado.estado_por_mensagem(True):
        assert cliente("s", "a") == {"pergunta_completa": "Como incluir maçã na dieta?"}
        assert cliente("s", "b") == {"pergunta_completa": "Como incluir maçã na dieta?"}
    assert len(sondas) == 1 and tentativas == [] and cliente.ultimo_erro == "ollama_fora"
    assert ExternoFalso.chamadas == ["a", "b"]


def test_falha_no_meio_da_mensagem_faz_o_resto_seguir_pelo_deepseek(monkeypatch, consentido):
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: True)
    tentativas = []
    _ollama_fora(monkeypatch, tentativas)
    cliente = ClienteJsonOllama("t")
    with estado.estado_por_mensagem(True):
        cliente("s", "a")
        cliente("s", "b")
    assert len(tentativas) == 1 and ExternoFalso.chamadas == ["a", "b"]


def test_mensagem_seguinte_confere_o_ollama_de_novo(monkeypatch, consentido):
    no_ar = [False, True]
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: no_ar.pop(0))
    monkeypatch.setattr(modulo, "chamar_ollama", lambda *a, **k: {"message": {"content": '{"ok": true}'}})
    cliente = ClienteJsonOllama("t")
    with estado.estado_por_mensagem(True):
        assert cliente("s", "a") == {"pergunta_completa": "Como incluir maçã na dieta?"}  # fora: DeepSeek
    with estado.estado_por_mensagem(True):
        assert cliente("s", "b") == {"ok": True}  # voltou: Ollama, sem pausa entre as mensagens


def test_sem_estado_da_mensagem_nada_e_conferido(monkeypatch):
    sondas = []
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: sondas.append(1) or False)
    monkeypatch.setattr(modulo, "chamar_ollama", lambda *a, **k: {"message": {"content": '{"ok": true}'}})
    assert ClienteJsonOllama("t")("s", "a") == {"ok": True} and sondas == []
