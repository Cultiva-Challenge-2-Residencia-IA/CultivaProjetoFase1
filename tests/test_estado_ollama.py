"""Ollama conferido uma vez por mensagem do chat, risco pelo DeepSeek com o Ollama fora e GET /chat/status
(issue #207)."""

import httpx
import pytest
from fastapi.testclient import TestClient

import src.agent.estado_ollama as estado
import src.agent.deepseek as deepseek
import src.api as api
from src.agent.contexto_externo import ESCOLHEU_EXTERNO
from src.chat.autenticacao import emitir_token
from src.chat.fatos import FatosSQLite
from src.chat.historico import HistoricoSQLite
from src.chat.servico import ServicoDeChat
from src.guardrails.risco import classificador_llm as risco
from src.guardrails.risco.classificador_llm import ClassificadorRiscoLLM
from src.models.schemas import ConsultantResponse
from src.orquestrador.roteamento import AREA_NUTRICAO

URL = "http://ollama.exemplo:11434"


@pytest.fixture
def consentido(monkeypatch):
    monkeypatch.setattr(deepseek, "modelo_externo_escolhivel", lambda: True)
    marca = ESCOLHEU_EXTERNO.set(True)
    yield
    ESCOLHEU_EXTERNO.reset(marca)


class _ExternoDoRisco:
    chamadas = []
    resposta = {"nivel": 1, "categoria": "nenhuma"}

    def __init__(self, **k):
        _ExternoDoRisco.nome = k.get("nome")

    def __call__(self, sistema, usuario):
        _ExternoDoRisco.chamadas.append((sistema, usuario))
        return _ExternoDoRisco.resposta


@pytest.fixture
def externo_do_risco(monkeypatch):
    _ExternoDoRisco.chamadas, _ExternoDoRisco.resposta = [], {"nivel": 1, "categoria": "nenhuma"}
    monkeypatch.setattr(risco, "ClienteJsonDeepSeek", _ExternoDoRisco)


def _ollama_responde(monkeypatch, tentativas=None, nivel=0):
    def chamar(*a, **k):
        if tentativas is not None:
            tentativas.append(1)
        return {"message": {"content": f'{{"nivel": {nivel}, "categoria": "nenhuma"}}'}}
    monkeypatch.setattr(risco, "chamar_ollama", chamar)


def _ollama_cai(monkeypatch, erro, tentativas=None):
    def chamar(*a, **k):
        if tentativas is not None:
            tentativas.append(1)
        raise erro
    monkeypatch.setattr(risco, "chamar_ollama", chamar)


# --- Camada LLM do risco pelo DeepSeek --------------------------------------------------------------------


def test_com_o_ollama_fora_e_o_consentimento_a_camada_de_risco_usa_o_deepseek(monkeypatch, consentido, externo_do_risco):
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: False)
    tentativas = []
    _ollama_responde(monkeypatch, tentativas)
    with estado.estado_por_mensagem(True):
        resultado = ClassificadorRiscoLLM("gemma", base_url=URL, limiar=3).classificar("quero me machucar")
    assert tentativas == [] and len(_ExternoDoRisco.chamadas) == 1
    assert _ExternoDoRisco.chamadas[0][1] == "quero me machucar"
    # Sem `nome`, o cliente não abre observação: a mensagem de risco nunca vai ao Langfuse em texto.
    assert _ExternoDoRisco.nome is None
    assert resultado is not None and resultado.nivel == 1 and not resultado.risco


def test_nivel_do_deepseek_acima_do_limiar_aciona_o_risco(monkeypatch, consentido, externo_do_risco):
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: False)
    _ExternoDoRisco.resposta = {"nivel": 8, "categoria": "ideacao_suicida"}
    with estado.estado_por_mensagem(True):
        resultado = ClassificadorRiscoLLM("gemma", base_url=URL, limiar=3).classificar("texto")
    assert resultado.risco and resultado.categorias == ["ideacao_suicida"]


def test_sem_consentimento_a_camada_de_risco_nao_chama_o_deepseek(monkeypatch, externo_do_risco):
    monkeypatch.setattr(deepseek, "modelo_externo_escolhivel", lambda: True)
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: False)
    with estado.estado_por_mensagem(True):
        assert ClassificadorRiscoLLM("gemma", base_url=URL).classificar("texto") is None
    assert _ExternoDoRisco.chamadas == []


def test_llama_guard_nao_vai_ao_deepseek(monkeypatch, consentido, externo_do_risco):
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: False)
    with estado.estado_por_mensagem(True):
        assert ClassificadorRiscoLLM("llama-guard3:1b", base_url=URL).classificar("texto") is None
    assert _ExternoDoRisco.chamadas == []


def test_ollama_no_ar_responde_sem_deepseek(monkeypatch, consentido, externo_do_risco):
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: True)
    _ollama_responde(monkeypatch, nivel=2)
    with estado.estado_por_mensagem(True):
        resultado = ClassificadorRiscoLLM("gemma", base_url=URL, limiar=3).classificar("texto")
    assert resultado.nivel == 2 and _ExternoDoRisco.chamadas == []


@pytest.mark.parametrize("erro", [httpx.ConnectError("x"), httpx.ReadError("x"), httpx.ReadTimeout("x"),
                                  httpx.RemoteProtocolError("x")])
def test_falha_do_ollama_no_meio_manda_o_risco_e_o_resto_da_mensagem_ao_deepseek(monkeypatch, consentido,
                                                                              externo_do_risco, erro):
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: True)
    tentativas = []
    _ollama_cai(monkeypatch, erro, tentativas)
    classificador = ClassificadorRiscoLLM("gemma", base_url=URL, limiar=3)
    with estado.estado_por_mensagem(True):
        assert classificador.classificar("a") is not None  # cai no Ollama, segue pelo DeepSeek
        assert classificador.classificar("b") is not None  # mensagem já marcada como fora: nem tenta
        assert estado.ollama_fora(URL)
    assert len(tentativas) == 1 and len(_ExternoDoRisco.chamadas) == 2


def test_sem_estado_da_mensagem_o_classificador_segue_como_antes(monkeypatch, consentido, externo_do_risco):
    """Avaliação (src/evaluation) usa o classificador fora do chat: Ollama que falha é só o léxico."""
    _ollama_cai(monkeypatch, httpx.ConnectError("x"))
    assert ClassificadorRiscoLLM("gemma", base_url=URL).classificar("texto") is not None  # via DeepSeek, com consentimento
    marca = ESCOLHEU_EXTERNO.set(False)
    try:
        assert ClassificadorRiscoLLM("gemma", base_url=URL).classificar("texto") is None
    finally:
        ESCOLHEU_EXTERNO.reset(marca)


# --- Estado no serviço do chat ------------------------------------------------------------------------


class _Agente:
    def responder(self, pergunta, top_k, consultas_extras, historico, fatos=(), contexto_app=None):
        return ConsultantResponse(
            response_id="r", original_query=pergunta, effective_query=pergunta, intent_category="educativa",
            evidence_grade="alta", evidence_summary="Resposta [T1].", physiological_mechanism="",
            protocol_findings="", practical_recommendations=[], guardrail_triggered=False,
            fundamentacao_status="llm_citacoes_validas", limitations="", retrieved_chunks=[],
            prompt_version="t", corpus_version="t", model_version="t", fontes_version="t")


class _LlmQueConfere:
    base_url = URL

    def __call__(self, sistema, usuario):
        estado.ollama_fora(self.base_url)
        return None


def _servico(tmp_path, exigir_llm, llm=None, risco_llm=None):
    db = tmp_path / "chat.sqlite3"
    return ServicoDeChat(agentes={AREA_NUTRICAO: _Agente()}, historico=HistoricoSQLite(db), fatos=FatosSQLite(db),
                         llm=llm, risco_llm=risco_llm, reescrita_com_llm=llm is not None, exigir_llm=exigir_llm)


def test_o_servico_confere_o_ollama_uma_vez_por_mensagem_e_de_novo_na_seguinte(tmp_path, monkeypatch):
    sondas = []
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: sondas.append(1) or True)
    servico = _servico(tmp_path, True, llm=_LlmQueConfere())
    servico.enviar("nutricao", "u1", "c1", "Qual a importância das fibras?")
    assert len(sondas) == 1
    servico.enviar("nutricao", "u1", "c1", "E as proteínas?")
    assert len(sondas) == 2


def test_o_servico_sem_exigir_llm_nao_confere_o_ollama(tmp_path, monkeypatch):
    sondas = []
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: sondas.append(1) or True)
    _servico(tmp_path, False, llm=_LlmQueConfere()).enviar("nutricao", "u1", "c1", "Qual a importância das fibras?")
    assert sondas == []


def test_mensagem_de_risco_pelo_lexico_nao_confere_o_ollama(tmp_path, monkeypatch):
    sondas = []
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: sondas.append(1) or False)
    resposta = _servico(tmp_path, True, llm=_LlmQueConfere()).enviar("nutricao", "u1", "c1", "quero me matar hoje")
    assert resposta.tipo == "risco" and sondas == []


# --- GET /chat/status -------------------------------------------------------------------------------


@pytest.fixture
def cliente_da_api(monkeypatch):
    monkeypatch.setenv("CULTIVA_AUTH_SEGREDO", "segredo-de-teste-com-mais-de-32-caracteres-xx")
    monkeypatch.delenv("CULTIVA_AUTH_DESLIGADA", raising=False)
    monkeypatch.delenv("CULTIVA_SUPABASE_URL", raising=False)
    estado.limpar_cache_do_status()
    yield TestClient(api.app)
    estado.limpar_cache_do_status()


def _cabecalho():
    return {"Authorization": "Bearer " + emitir_token("u1", b"segredo-de-teste-com-mais-de-32-caracteres-xx")}


def test_status_exige_token(cliente_da_api):
    assert cliente_da_api.get("/chat/status").status_code == 401


def test_status_diz_se_o_ollama_esta_no_ar_e_guarda_o_resultado_por_alguns_segundos(cliente_da_api, monkeypatch):
    respostas = [True, False]
    sondas = []
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: sondas.append(1) or respostas[len(sondas) - 1])
    assert cliente_da_api.get("/chat/status", headers=_cabecalho()).json() == {"ia_local": True}
    assert cliente_da_api.get("/chat/status", headers=_cabecalho()).json() == {"ia_local": True}  # em cache
    assert len(sondas) == 1
    estado.limpar_cache_do_status()
    assert cliente_da_api.get("/chat/status", headers=_cabecalho()).json() == {"ia_local": False}


def test_status_nao_gasta_o_limite_por_minuto_do_chat(cliente_da_api, monkeypatch):
    monkeypatch.setattr(estado, "ollama_no_ar", lambda *a, **k: True)
    for _ in range(api.LIMITE_POR_MINUTO + 3):
        assert cliente_da_api.get("/chat/status", headers=_cabecalho()).status_code == 200
