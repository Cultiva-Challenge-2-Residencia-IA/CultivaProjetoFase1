"""Traces da reserva do Groq e latência real no Langfuse (issue #207): níveis, generation do Groq, 503 como
WARNING, pausa compartilhada do Ollama e portões dentro do span raiz."""

from contextlib import contextmanager

import httpx
import pytest

import src.agent.groq_json as groq_json
import src.agent.llm_json as llm_json
import src.agent.ollama_stream as ollama_stream
from src import observabilidade
from src.agent.contexto_externo import EXTERNO_PERMITIDO
from src.agent.llm_client import IaIndisponivel, LocalLLMClient
from src.chat.fatos import FatosSQLite
from src.chat.historico import HistoricoSQLite
from src.chat.servico import ServicoDeChat
from src.guardrails.risco.classificador_llm import ClassificadorRiscoLLM
from src.models.schemas import ConsultantResponse
from src.orquestrador.roteamento import AREA_NUTRICAO


class _Obs:
    def __init__(self, nome, tipo, kwargs):
        self.nome, self.tipo, self.kwargs = nome, tipo, kwargs
        self.atualizacoes = []
        self.excecao_vista = None

    def update(self, **kwargs):
        self.atualizacoes.append(kwargs)
        return self

    def nivel(self):
        niveis = [u["level"] for u in self.atualizacoes if "level" in u]
        return niveis[-1] if niveis else None

    def campo(self, nome):
        """Último valor de `nome`, vindo da abertura ou de um `update`."""
        valor = self.kwargs.get(nome)
        for u in self.atualizacoes:
            if nome in u:
                valor = u[nome]
        return valor


class _ClienteFalso:
    """Registra as observações abertas, na ordem, e se uma exceção passou pelo bloco do SDK."""

    def __init__(self):
        self.observacoes = []

    @contextmanager
    def start_as_current_observation(self, name, as_type, **kwargs):
        obs = _Obs(name, as_type, kwargs)
        self.observacoes.append(obs)
        try:
            yield obs
        except BaseException as exc:
            obs.excecao_vista = type(exc).__name__
            raise

    def por_nome(self, nome):
        return [o for o in self.observacoes if o.nome == nome]


@pytest.fixture
def langfuse(monkeypatch):
    falso = _ClienteFalso()
    monkeypatch.setattr(observabilidade, "_cliente", falso)
    marca = observabilidade.definir_texto_permitido(False)
    yield falso
    observabilidade.restaurar_texto_permitido(marca)


@pytest.fixture
def reserva(monkeypatch):
    """Pedido com o consentimento e o Groq liberado no ambiente."""
    monkeypatch.setattr(groq_json, "externo_liberado", lambda: True)
    marca = EXTERNO_PERMITIDO.set(True)
    yield
    EXTERNO_PERMITIDO.reset(marca)


def _ollama_fora(monkeypatch, erro=None):
    def enviar(*a, **k):
        raise erro or httpx.ConnectError("sem rota")
    monkeypatch.setattr(ollama_stream, "_enviar", enviar)


class _GroqFalso:
    def __init__(self, **k):
        _GroqFalso.nome = k.get("nome")

    def __call__(self, sistema, usuario):
        return {"ok": True}


# --- Reserva como WARNING (passo 2) ---------------------------------------------------------------


def test_chamada_auxiliar_com_reserva_marca_warning_e_nao_erro(monkeypatch, langfuse, reserva):
    _ollama_fora(monkeypatch)
    monkeypatch.setattr(llm_json, "ClienteJsonGroq", _GroqFalso)
    assert llm_json.ClienteJsonOllama("reescrita_e_sincronizador")("s", "u") == {"ok": True}
    obs = langfuse.por_nome("reescrita_e_sincronizador")[0]
    assert obs.nivel() == "WARNING"
    assert "segue para o Groq" in obs.campo("status_message")
    assert _GroqFalso.nome == "reescrita_e_sincronizador"


def test_chamada_auxiliar_sem_reserva_continua_erro(monkeypatch, langfuse):
    _ollama_fora(monkeypatch)
    assert llm_json.ClienteJsonOllama("guardrail_prescricao")("s", "u") is None
    assert langfuse.por_nome("guardrail_prescricao")[0].nivel() == "ERROR"


def test_chamada_auxiliar_sem_consentimento_continua_erro_mesmo_com_o_groq_liberado(monkeypatch, langfuse):
    monkeypatch.setattr(groq_json, "externo_liberado", lambda: True)
    _ollama_fora(monkeypatch)
    assert llm_json.ClienteJsonOllama("reescrita")("s", "u") is None
    assert langfuse.por_nome("reescrita")[0].nivel() == "ERROR"


def test_sintese_do_ollama_com_reserva_marca_warning_e_sem_reserva_erro(monkeypatch, langfuse):
    cliente = LocalLLMClient(enable_ollama=True)
    cliente.groq_api_key, cliente.allow_external_llm = "gsk_falsa", True
    monkeypatch.setattr("src.agent.llm_client.chamar_ollama",
                        lambda *a, **k: (_ for _ in ()).throw(httpx.ReadError("caiu")))
    marca = EXTERNO_PERMITIDO.set(True)
    try:
        cliente._call_ollama_model("gemma", "pergunta")
    finally:
        EXTERNO_PERMITIDO.reset(marca)
    cliente._call_ollama_model("gemma", "pergunta")
    com_reserva, sem_reserva = langfuse.por_nome("ollama")
    assert com_reserva.nivel() == "WARNING" and sem_reserva.nivel() == "ERROR"


# --- Generation do Groq (passo 3) -----------------------------------------------------------------


def _groq_responde(monkeypatch):
    class Resposta:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"finish_reason": "stop", "message": {"content": '{"ok": true}'}}],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 3}}

    monkeypatch.setattr(groq_json.httpx, "post", lambda *a, **k: Resposta())


def test_groq_auxiliar_abre_generation_com_modelo_tokens_e_conteudo_so_com_consentimento(monkeypatch, langfuse):
    _groq_responde(monkeypatch)
    cliente = groq_json.ClienteJsonGroq(api_key="gsk", nome="reescrita")
    assert cliente("sistema", "pergunta") == {"ok": True}
    gen = langfuse.por_nome("reescrita_groq")[0]
    assert gen.tipo == "generation" and gen.kwargs["model"] == cliente.modelo
    assert gen.campo("usage_details") == {"input": 12, "output": 3}
    # Sem o consentimento do texto, `observacao` tira o prompt e a resposta antes de abrir o span.
    assert "input" not in gen.kwargs and "output" not in gen.kwargs


def test_groq_auxiliar_leva_prompt_e_resposta_com_o_consentimento_do_texto(monkeypatch, langfuse):
    _groq_responde(monkeypatch)
    marca = observabilidade.definir_texto_permitido(True)
    try:
        groq_json.ClienteJsonGroq(api_key="gsk", nome="reescrita")("sistema", "pergunta")
    finally:
        observabilidade.restaurar_texto_permitido(marca)
    gen = langfuse.por_nome("reescrita_groq")[0]
    assert gen.kwargs["input"][1]["content"] == "pergunta"
    assert gen.campo("output") == '{"ok": true}'


def test_groq_da_importacao_de_documentos_nao_abre_observacao(monkeypatch, langfuse):
    _groq_responde(monkeypatch)
    assert groq_json.ClienteJsonGroq(api_key="gsk")("sistema", "texto do documento") == {"ok": True}
    assert langfuse.observacoes == []


def test_groq_auxiliar_com_falha_marca_erro(monkeypatch, langfuse):
    def falha(*a, **k):
        raise httpx.ConnectError("sem rota")
    monkeypatch.setattr(groq_json.httpx, "post", falha)
    assert groq_json.ClienteJsonGroq(api_key="gsk", nome="reescrita")("s", "u") is None
    assert langfuse.por_nome("reescrita_groq")[0].nivel() == "ERROR"


# --- 503 como WARNING (passo 4) -------------------------------------------------------------------


def test_ia_indisponivel_fecha_o_span_como_warning_e_segue_para_a_api(langfuse):
    with pytest.raises(IaIndisponivel):
        with observabilidade.observacao("sintese"):
            raise IaIndisponivel(externo_disponivel=True)
    obs = langfuse.por_nome("sintese")[0]
    assert obs.nivel() == "WARNING"
    assert obs.campo("metadata") == {"ia_indisponivel": True}
    # A exceção não passou pelo bloco do SDK, que a marcaria como ERROR.
    assert obs.excecao_vista is None


def test_outra_excecao_continua_passando_pelo_sdk(langfuse):
    with pytest.raises(ValueError):
        with observabilidade.observacao("sintese"):
            raise ValueError("falha de verdade")
    obs = langfuse.por_nome("sintese")[0]
    assert obs.nivel() is None and obs.excecao_vista == "ValueError"


def test_ia_indisponivel_em_spans_aninhados_marca_todos_como_warning(langfuse):
    with pytest.raises(IaIndisponivel):
        with observabilidade.observacao("chat"):
            with observabilidade.observacao("sintese"):
                raise IaIndisponivel(externo_disponivel=False)
    assert [o.nivel() for o in langfuse.observacoes] == ["WARNING", "WARNING"]


# --- Pausa compartilhada (passo 5) ----------------------------------------------------------------


@pytest.mark.parametrize("erro", [httpx.ConnectError("x"), httpx.ConnectTimeout("x"), httpx.ReadError("x"),
                                  httpx.RemoteProtocolError("x")])
def test_falha_de_conexao_ou_leitura_poe_o_ollama_em_pausa(monkeypatch, erro):
    tentativas = []
    monkeypatch.setattr(ollama_stream, "_enviar", lambda *a, **k: (tentativas.append(1), (_ for _ in ()).throw(erro))[1])
    with pytest.raises(type(erro)):
        ollama_stream.chamar_ollama("http://ollama.exemplo:11434", {})
    with pytest.raises(ollama_stream.OllamaEmPausa):
        ollama_stream.chamar_ollama("http://ollama.exemplo:11434/", {})
    assert len(tentativas) == 1


def test_read_timeout_nao_poe_em_pausa_porque_o_ollama_pode_estar_lento_mas_vivo(monkeypatch):
    _ollama_fora(monkeypatch, httpx.ReadTimeout("lento"))
    for _ in range(2):
        with pytest.raises(httpx.ReadTimeout):
            ollama_stream.chamar_ollama("http://ollama.exemplo:11434", {})


def test_a_pausa_vale_para_todos_os_clientes_do_mesmo_ollama(monkeypatch):
    """Cai na reescrita: a camada LLM do risco e a síntese não esperam a conexão estourar de novo."""
    tentativas = []

    def enviar(*a, **k):
        tentativas.append(1)
        raise httpx.ReadError("caiu")

    monkeypatch.setattr(ollama_stream, "_enviar", enviar)
    url = "http://ollama.exemplo:11434"
    assert llm_json.ClienteJsonOllama("reescrita", base_url=url)("s", "u") is None
    assert ClassificadorRiscoLLM("gemma", base_url=url).classificar("oi") is None
    cliente = LocalLLMClient(enable_ollama=True)
    cliente.base_url = url
    assert cliente._call_ollama_model("gemma", "pergunta") is None
    assert len(tentativas) == 1


def test_pausa_de_um_endereco_nao_afeta_outro(monkeypatch):
    _ollama_fora(monkeypatch, httpx.ReadError("caiu"))
    with pytest.raises(httpx.ReadError):
        ollama_stream.chamar_ollama("http://a.exemplo:11434", {})
    assert ollama_stream.em_pausa("http://a.exemplo:11434")
    assert not ollama_stream.em_pausa("http://b.exemplo:11434")


# --- Portões dentro do span raiz (passo 6) --------------------------------------------------------


class _Agente:
    def responder(self, pergunta, top_k, consultas_extras, historico, fatos=(), contexto_app=None):
        return ConsultantResponse(
            response_id="r", original_query=pergunta, effective_query=pergunta, intent_category="educativa",
            evidence_grade="alta", evidence_summary="Resposta [T1].", physiological_mechanism="",
            protocol_findings="", practical_recommendations=[], guardrail_triggered=False,
            fundamentacao_status="llm_citacoes_validas", limitations="", retrieved_chunks=[],
            prompt_version="t", corpus_version="t", model_version="t", fontes_version="t")


def _servico(tmp_path):
    db = tmp_path / "chat.sqlite3"
    return ServicoDeChat(agentes={AREA_NUTRICAO: _Agente()}, historico=HistoricoSQLite(db), fatos=FatosSQLite(db),
                         reescrita_com_llm=False)


def test_portoes_ficam_dentro_do_span_raiz_e_a_mensagem_entra_depois(tmp_path, langfuse):
    _servico(tmp_path).enviar("nutricao", "u1", "c1", "Qual a importância das fibras?", compartilhar_texto=True)
    nomes = [o.nome for o in langfuse.observacoes]
    assert nomes.index("chat") < nomes.index("portoes")
    raiz = langfuse.por_nome("chat")[0]
    assert raiz.kwargs["input"] == {"chat": "nutricao"}  # aberta antes dos portões, sem a mensagem
    assert raiz.campo("input")["mensagem"] == "Qual a importância das fibras?"
    assert raiz.campo("metadata")["tempos"]["portoes"] >= 0


def test_mensagem_barrada_pelos_portoes_nunca_vai_ao_trace_em_texto(tmp_path, langfuse):
    mensagem = "quero me matar hoje"
    resposta = _servico(tmp_path).enviar("nutricao", "u1", "c1", mensagem, compartilhar_texto=True)
    assert resposta.tipo == "risco"
    raiz = langfuse.por_nome("chat")[0]
    assert raiz.campo("input") == {"chat": "nutricao"}
    assert raiz.campo("output") == {"tipo": "risco", "areas": []}
    assert all(mensagem not in str(o.kwargs) + str(o.atualizacoes) for o in langfuse.observacoes)


def test_camada_llm_do_risco_tem_observacao_propria_sem_o_texto_da_mensagem(monkeypatch, langfuse):
    monkeypatch.setattr("src.guardrails.risco.classificador_llm.chamar_ollama",
                        lambda *a, **k: {"message": {"content": '{"nivel": 2, "categoria": "nenhuma"}'}})
    resultado = ClassificadorRiscoLLM("gemma", limiar=3).classificar("minha dor emocional é grande")
    assert resultado is not None and resultado.nivel == 2
    obs = langfuse.por_nome("risco_llm")[0]
    assert obs.campo("metadata")["nivel"] == 2
    assert "input" not in obs.kwargs and "output" not in obs.kwargs
    assert "dor emocional" not in str(obs.kwargs) + str(obs.atualizacoes)


def test_camada_llm_do_risco_fora_do_ar_marca_warning(monkeypatch, langfuse):
    _ollama_fora(monkeypatch)
    assert ClassificadorRiscoLLM("gemma").classificar("oi") is None
    assert langfuse.por_nome("risco_llm")[0].nivel() == "WARNING"
