"""Texto das conversas nos traces do Langfuse só com o consentimento do Usuário (ADR 0003, decisão 8)."""

import pytest
from fastapi.testclient import TestClient

import src.api as api
import src.observabilidade as obs
from src.chat.servico import ServicoDeChat


class ObservacaoFalsa:
    def __init__(self):
        self.atualizacoes = []

    def update(self, **kwargs):
        self.atualizacoes.append(kwargs)
        return self

    def score_trace(self, **kwargs):
        self.atualizacoes.append({"score": kwargs})


class ClienteFalso:
    def __init__(self):
        self.criadas = []
        self.obs = ObservacaoFalsa()

    def start_as_current_observation(self, **kwargs):
        self.criadas.append(kwargs)
        cliente = self

        class Contexto:
            def __enter__(self):
                return cliente.obs

            def __exit__(self, *a):
                return False
        return Contexto()


@pytest.fixture
def cliente(monkeypatch):
    falso = ClienteFalso()
    monkeypatch.setattr(obs, "_cliente", falso)
    return falso


def test_sem_consentimento_input_e_output_nunca_chegam_ao_langfuse(cliente):
    marca = obs.definir_texto_permitido(False)
    try:
        with obs.observacao("chat", input={"mensagem": "tenho diabetes"}, metadata={"modelo": "gemma"}) as o:
            o.update(output={"texto": "resposta com dado de saúde"}, metadata={"tempo": 1.2},
                     status_message="ValueError: texto da pergunta no erro", level="ERROR")
    finally:
        obs.restaurar_texto_permitido(marca)
    assert "input" not in cliente.criadas[0] and cliente.criadas[0]["metadata"] == {"modelo": "gemma"}
    enviado = cliente.obs.atualizacoes[0]
    assert "output" not in enviado and enviado["metadata"] == {"tempo": 1.2}
    assert enviado["status_message"] == "ValueError" and enviado["level"] == "ERROR"


def test_com_consentimento_o_texto_vai_normalmente(cliente):
    marca = obs.definir_texto_permitido(True)
    try:
        with obs.observacao("chat", input={"mensagem": "oi"}) as o:
            o.update(output={"texto": "olá"})
    finally:
        obs.restaurar_texto_permitido(marca)
    assert cliente.criadas[0]["input"] == {"mensagem": "oi"}
    assert cliente.obs.atualizacoes[0]["output"] == {"texto": "olá"}


def test_scores_continuam_passando_sem_o_texto(cliente):
    marca = obs.definir_texto_permitido(False)
    try:
        with obs.observacao("chat") as o:
            o.score_trace(name="nao_sei", value=1.0, data_type="NUMERIC")
    finally:
        obs.restaurar_texto_permitido(marca)
    assert cliente.obs.atualizacoes[0] == {"score": {"name": "nao_sei", "value": 1.0, "data_type": "NUMERIC"}}


@pytest.mark.parametrize("modo,consentiu,esperado", [
    ("consentimento", False, False), ("consentimento", True, True),
    ("sempre", False, True), ("nunca", True, False),
])
def test_regra_do_chat_por_modo(monkeypatch, modo, consentiu, esperado):
    monkeypatch.setattr(obs, "LANGFUSE_TEXTO_DO_CHAT", modo)
    assert obs.texto_do_chat_permitido(consentiu) is esperado


def test_o_padrao_fora_do_chat_e_sem_texto():
    assert obs.texto_permitido() is False


def test_servico_liga_o_texto_so_com_o_aceite_e_restaura_depois(monkeypatch):
    vistos = []
    servico = ServicoDeChat.__new__(ServicoDeChat)
    servico.exigir_llm = False
    servico._enviar = lambda *a, **k: vistos.append(obs.texto_permitido())
    servico.enviar("nutricao", "u", "c", "oi", compartilhar_texto=True)
    servico.enviar("nutricao", "u", "c", "oi", compartilhar_texto=False)
    assert vistos == [True, False] and obs.texto_permitido() is False


def test_endpoint_repassa_compartilhar_texto(monkeypatch):
    monkeypatch.setenv("CULTIVA_AUTH_DESLIGADA", "true")
    monkeypatch.setattr(api, "LIMITE_POR_MINUTO", 0)
    recebido = {}

    class Servico:
        def enviar(self, chat, usuario_id, conversa_id, mensagem, top_k=None, permitir_externo=False,
                   compartilhar_texto=False):
            recebido["compartilhar_texto"] = compartilhar_texto
            raise api.IaIndisponivel(False)

    monkeypatch.setattr(api, "get_servico_de_chat", lambda: Servico())
    cliente = TestClient(api.app)
    corpo = {"usuario_id": "u", "conversa_id": "c", "mensagem": "Oi, tudo bem?"}
    cliente.post("/chat/nutricao", json=corpo)
    assert recebido["compartilhar_texto"] is False
    cliente.post("/chat/nutricao", json={**corpo, "compartilhar_texto": True})
    assert recebido["compartilhar_texto"] is True


def test_versao_vem_do_arquivo_release_quando_nao_ha_variavel(monkeypatch, tmp_path):
    arquivo = tmp_path / "RELEASE"
    arquivo.write_text("abc123def456\n", encoding="utf-8")
    monkeypatch.setattr(obs, "LANGFUSE_RELEASE", "")
    monkeypatch.setattr(obs, "arquivo_da_versao", lambda: arquivo)
    assert obs.versao_do_codigo() == "abc123def456"
    monkeypatch.setattr(obs, "LANGFUSE_RELEASE", "da-variavel")
    assert obs.versao_do_codigo() == "da-variavel"
