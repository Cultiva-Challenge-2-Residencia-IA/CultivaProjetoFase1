"""Groq como reserva do chat (ADR 0003, adendo de 2026-12-06): só depois do Ollama, só com o consentimento do
pedido e com o Groq liberado; sem LLM o chat não responde com a extrativa, levanta IaIndisponivel."""

import pytest
from fastapi.testclient import TestClient

import src.api as api
from src.agent.consultant_baseline import NutritionConsultantBaseline
from src.agent.llm_client import EXIGE_LLM, EXTERNO_PERMITIDO, IaIndisponivel
from src.chat.servico import ServicoDeChat

PERGUNTA = "Como a fibra solúvel da aveia reduz o colesterol LDL?"


def _citacao_do_prompt(user_prompt: str, n: int) -> str:
    corpo = user_prompt.split(f"--- [T{n}] (", 1)[1].split("---\n", 1)[1]
    return " ".join(corpo.split()[:6])


def _resposta_valida(user_prompt: str) -> dict:
    return {
        "evidence_summary": [{"frase": "A fibra solúvel da aveia reduz o colesterol LDL.", "trechos": [1],
                              "citacao": _citacao_do_prompt(user_prompt, 1)}],
        "physiological_mechanism": [{"frase": "Mecanismo do LLM.", "trechos": [1],
                                     "citacao": _citacao_do_prompt(user_prompt, 1)}],
    }


@pytest.fixture
def consultor(monkeypatch):
    c = NutritionConsultantBaseline(enable_ollama=True)
    cliente = c.llm_client
    cliente.provider = "ollama"
    cliente.groq_api_key = "gsk_chave_falsa"
    cliente.allow_external_llm = True
    cliente.enable_groq = False  # como no produto com LLM_PROVIDER=ollama
    cliente.chamadas = {"groq": 0, "ollama": 0}

    def groq(modelo, prompt, **k):
        cliente.chamadas["groq"] += 1
        return _resposta_valida(prompt)
    monkeypatch.setattr(cliente, "_call_groq_model", groq)
    return c


def _contexto(monkeypatch, exige=True, externo=False):
    marcas = (EXIGE_LLM.set(exige), EXTERNO_PERMITIDO.set(externo))
    yield
    EXTERNO_PERMITIDO.reset(marcas[1])
    EXIGE_LLM.reset(marcas[0])


@pytest.fixture
def sem_consentimento(monkeypatch):
    yield from _contexto(monkeypatch, True, False)


@pytest.fixture
def com_consentimento(monkeypatch):
    yield from _contexto(monkeypatch, True, True)


def test_ollama_fora_sem_consentimento_levanta_e_nao_chama_o_groq(consultor, monkeypatch, sem_consentimento):
    monkeypatch.setattr(consultor.llm_client, "is_ollama_available", lambda: False)
    with pytest.raises(IaIndisponivel) as erro:
        consultor.consult(PERGUNTA)
    assert erro.value.externo_disponivel is True
    assert consultor.llm_client.chamadas["groq"] == 0


def test_sem_groq_configurado_nao_oferece_o_externo(consultor, monkeypatch, sem_consentimento):
    consultor.llm_client.allow_external_llm = False
    monkeypatch.setattr(consultor.llm_client, "is_ollama_available", lambda: False)
    with pytest.raises(IaIndisponivel) as erro:
        consultor.consult(PERGUNTA)
    assert erro.value.externo_disponivel is False


def test_groq_recebe_o_mesmo_prompt_do_ollama_com_a_mascara(monkeypatch):
    """Decisão 7 do adendo ao ADR 0005, revista em 08/12/2026: a reserva não perde TACO, grafo,
    Histórico, Fatos nem Contexto do App; só os dados pessoais saem."""
    from src.agent.llm_client import LocalLLMClient

    cliente = LocalLLMClient(enable_ollama=False, provider="groq")
    cliente.allow_external_llm = True
    cliente.groq_model = "fake-groq"
    cliente.groq_fallback_model = ""
    monkeypatch.setattr(cliente, "is_groq_available", lambda: True)
    recebidos = []

    def groq(modelo, prompt, **kwargs):
        recebidos.append(prompt)
        return None

    monkeypatch.setattr(cliente, "_call_groq_model", groq)
    marca = EXIGE_LLM.set(False)
    try:
        cliente.generate_structured_synthesis(
            PERGUNTA,
            [],
            taco_context_str="SEGREDO_TACO",
            graph_context_str="SEGREDO_GRAFO",
            historico="SEGREDO_HISTORICO, me ligue em (11) 98765-4321",
            fatos="SEGREDO_FATOS, CPF 123.456.789-09",
            contexto_app="SEGREDO_APP, ana@exemplo.com",
        )
    finally:
        EXIGE_LLM.reset(marca)

    assert recebidos
    assert PERGUNTA in recebidos[0]
    for dado in ("SEGREDO_TACO", "SEGREDO_GRAFO", "SEGREDO_HISTORICO", "SEGREDO_FATOS", "SEGREDO_APP"):
        assert dado in recebidos[0]
    for pessoal in ("98765-4321", "123.456.789-09", "ana@exemplo.com"):
        assert pessoal not in recebidos[0]
    assert "[TELEFONE]" in recebidos[0] and "[CPF]" in recebidos[0] and "[EMAIL]" in recebidos[0]


def test_ollama_fora_com_consentimento_usa_o_groq_com_a_mesma_checagem_de_citacao(
        consultor, monkeypatch, com_consentimento):
    monkeypatch.setattr(consultor.llm_client, "is_ollama_available", lambda: False)
    res = consultor.consult(PERGUNTA)
    assert res.model_used.startswith("groq:") and res.fundamentacao_status == "llm_citacoes_validas"
    assert consultor.llm_client.chamadas["groq"] == 1


def test_groq_sem_citacao_valida_nao_sai_como_resposta(consultor, monkeypatch, com_consentimento):
    monkeypatch.setattr(consultor.llm_client, "is_ollama_available", lambda: False)
    monkeypatch.setattr(consultor.llm_client, "_call_groq_model", lambda *a, **k: {
        "evidence_summary": "Texto sem citação.", "physiological_mechanism": "x", "protocol_findings": "y"})
    res = consultor.consult(PERGUNTA)
    assert res.fundamentacao_status == "extrativa_apos_citacao_invalida" and not res.model_used.startswith("groq:")


def test_ollama_no_ar_vem_antes_do_groq_mesmo_com_consentimento(consultor, monkeypatch, com_consentimento):
    monkeypatch.setattr(consultor.llm_client, "is_ollama_available", lambda: True)
    monkeypatch.setattr(consultor.llm_client, "_call_ollama_model", lambda modelo, prompt, **k: _resposta_valida(prompt))
    res = consultor.consult(PERGUNTA)
    assert res.model_used.startswith("ollama:") and consultor.llm_client.chamadas["groq"] == 0


def test_ollama_no_ar_que_falha_cai_no_groq_com_consentimento(consultor, monkeypatch, com_consentimento):
    monkeypatch.setattr(consultor.llm_client, "is_ollama_available", lambda: True)
    monkeypatch.setattr(consultor.llm_client, "_call_ollama_model", lambda *a, **k: None)
    res = consultor.consult(PERGUNTA)
    assert res.model_used.startswith("groq:")


def test_ollama_que_falha_sem_consentimento_levanta_em_vez_da_extrativa(consultor, monkeypatch, sem_consentimento):
    monkeypatch.setattr(consultor.llm_client, "is_ollama_available", lambda: True)
    monkeypatch.setattr(consultor.llm_client, "_call_ollama_model", lambda *a, **k: None)
    with pytest.raises(IaIndisponivel):
        consultor.consult(PERGUNTA)


def test_fora_do_chat_a_extrativa_continua_valendo(consultor, monkeypatch):
    """Sem o contexto do chat (avaliação, /consult), nada muda: sem LLM, a síntese extrativa."""
    monkeypatch.setattr(consultor.llm_client, "is_ollama_available", lambda: False)
    res = consultor.consult(PERGUNTA)
    assert res.model_used == "local_extractive_synthesis" and consultor.llm_client.chamadas["groq"] == 0


def test_servico_define_e_restaura_as_variaveis_de_contexto():
    vistos = {}

    class Agente:
        def responder(self, *a, **k):
            vistos["exige"], vistos["externo"] = EXIGE_LLM.get(), EXTERNO_PERMITIDO.get()
            raise IaIndisponivel(True)

    servico = ServicoDeChat.__new__(ServicoDeChat)
    servico.exigir_llm = True
    servico._enviar = lambda *a, **k: Agente().responder()
    with pytest.raises(IaIndisponivel):
        servico.enviar("nutricao", "u", "c", "oi", permitir_externo=True)
    assert vistos == {"exige": True, "externo": True}
    assert EXIGE_LLM.get() is False and EXTERNO_PERMITIDO.get() is False


def test_endpoint_responde_503_com_codigo_e_externo_disponivel(monkeypatch):
    monkeypatch.setenv("CULTIVA_AUTH_DESLIGADA", "true")
    monkeypatch.setattr(api, "LIMITE_POR_MINUTO", 0)
    recebido = {}

    class Servico:
        def enviar(self, chat, usuario_id, conversa_id, mensagem, top_k=None, permitir_externo=False,
                   compartilhar_texto=False):
            recebido["permitir_externo"] = permitir_externo
            raise IaIndisponivel(True)

    monkeypatch.setattr(api, "get_servico_de_chat", lambda: Servico())
    corpo = {"usuario_id": "u", "conversa_id": "c", "mensagem": "Quanta fibra devo comer?", "permitir_externo": True}
    r = TestClient(api.app).post("/chat/nutricao", json=corpo)
    assert r.status_code == 503
    assert r.json()["codigo"] == "ia_local_indisponivel" and r.json()["externo_disponivel"] is True
    assert recebido["permitir_externo"] is True


def _http_429():
    import httpx
    return httpx.HTTPStatusError("429", request=httpx.Request("POST", "https://x"),
                                 response=httpx.Response(429, request=httpx.Request("POST", "https://x")))


def test_groq_com_429_levanta_com_o_motivo_limite_externo(consultor, monkeypatch, com_consentimento):
    from src.agent.contexto_externo import LIMITE_EXTERNO
    monkeypatch.setattr(consultor.llm_client, "is_ollama_available", lambda: False)

    class Resposta:
        def post(self, *a, **k):
            raise _http_429()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    import src.agent.llm_client as modulo
    # O _call_groq_model real é quem vê o 429: desfaz a simulação do fixture.
    monkeypatch.setattr(consultor.llm_client, "_call_groq_model",
                        modulo.LocalLLMClient._call_groq_model.__get__(consultor.llm_client))
    monkeypatch.setattr(modulo.httpx, "Client", lambda *a, **k: Resposta())
    marca = LIMITE_EXTERNO.set({"atingido": False})
    try:
        with pytest.raises(IaIndisponivel) as erro:
            consultor.consult(PERGUNTA)
    finally:
        LIMITE_EXTERNO.reset(marca)
    assert erro.value.limite_externo is True


def test_sem_429_o_limite_externo_fica_falso(consultor, monkeypatch, com_consentimento):
    monkeypatch.setattr(consultor.llm_client, "is_ollama_available", lambda: False)
    monkeypatch.setattr(consultor.llm_client, "_call_groq_model", lambda *a, **k: None)
    with pytest.raises(IaIndisponivel) as erro:
        consultor.consult(PERGUNTA)
    assert erro.value.limite_externo is False


def test_endpoint_informa_limite_externo(monkeypatch):
    monkeypatch.setenv("CULTIVA_AUTH_DESLIGADA", "true")
    monkeypatch.setattr(api, "LIMITE_POR_MINUTO", 0)

    class Servico:
        def enviar(self, *a, **k):
            raise IaIndisponivel(False, limite_externo=True)

    monkeypatch.setattr(api, "get_servico_de_chat", lambda: Servico())
    r = TestClient(api.app).post("/chat/nutricao", json={"usuario_id": "u", "conversa_id": "c", "mensagem": "Oi, tudo bem?"})
    assert r.status_code == 503 and r.json()["limite_externo"] is True
