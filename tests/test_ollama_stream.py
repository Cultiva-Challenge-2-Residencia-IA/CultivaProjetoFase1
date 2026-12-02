"""Chamada ao Ollama com streaming e limite de inatividade, sem teto de tempo total (issue #128)."""

import json

import httpx
import pytest

from src.agent import ollama_stream
from src.agent.llm_json import ClienteJsonOllama
from src.agent.ollama_stream import chamar_ollama, juntar_resposta, tempo_limite


def _ndjson(*linhas):
    return "\n".join(json.dumps(linha) for linha in linhas) + "\n"


def _cliente_com(monkeypatch, responder, enviados):
    original = httpx.Client

    def fabrica(**kwargs):
        enviados.append(kwargs["timeout"])

        def transporte(pedido):
            enviados.append(json.loads(pedido.content))
            return responder(pedido)
        return original(transport=httpx.MockTransport(transporte), **kwargs)

    monkeypatch.setattr(ollama_stream.httpx, "Client", fabrica)


def test_sem_teto_total_e_com_limite_de_inatividade():
    limite = tempo_limite(90)
    assert limite.read == 90 and limite.write == 90
    assert limite.connect == ollama_stream.OLLAMA_CONEXAO


def test_junta_os_pedacos_do_streaming_e_guarda_os_campos_do_fim():
    texto = _ndjson(
        {"message": {"role": "assistant", "content": '{"pergunta'}, "done": False},
        {"message": {"role": "assistant", "content": '_completa": "x"}'}, "done": False},
        {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop",
         "prompt_eval_count": 773, "eval_count": 141},
    )
    dados = juntar_resposta(httpx.Response(200, text=texto))
    assert dados["message"]["content"] == '{"pergunta_completa": "x"}'
    assert dados["done_reason"] == "stop" and dados["eval_count"] == 141


def test_resposta_sem_streaming_tambem_e_aceita():
    dados = juntar_resposta(httpx.Response(200, text=json.dumps({"message": {"content": "{}"}, "done": True})))
    assert dados["message"]["content"] == "{}"


def test_linha_de_erro_do_ollama_vira_excecao():
    with pytest.raises(RuntimeError, match="sem memória"):
        juntar_resposta(httpx.Response(200, text=_ndjson({"error": "sem memória"})))


def test_pedido_vai_com_streaming_e_o_cliente_json_le_a_resposta(monkeypatch):
    enviados = []
    texto = _ndjson({"message": {"content": '{"ok": '}}, {"message": {"content": "true}"}, "done": True})
    _cliente_com(monkeypatch, lambda pedido: httpx.Response(200, text=texto), enviados)
    assert ClienteJsonOllama("teste")("sistema", "usuario") == {"ok": True}
    limite, payload = enviados
    assert payload["stream"] is True and payload["format"] == "json"
    assert limite.read == ollama_stream.OLLAMA_INATIVIDADE


def test_inatividade_estourada_vira_none_no_cliente_json(monkeypatch):
    def parado(pedido):
        raise httpx.ReadTimeout("sem pedaço", request=pedido)

    _cliente_com(monkeypatch, parado, [])
    cliente = ClienteJsonOllama("teste")
    assert cliente("sistema", "usuario") is None
    assert cliente.ultimo_erro == "ReadTimeout"


def test_chamar_ollama_usa_o_limite_de_inatividade_pedido(monkeypatch):
    enviados = []
    _cliente_com(monkeypatch, lambda pedido: httpx.Response(200, text=_ndjson({"message": {"content": "{}"}})),
                 enviados)
    chamar_ollama("http://ollama:11434/", {"model": "m", "stream": False}, inatividade=15)
    assert enviados[0].read == 15 and enviados[1]["stream"] is True


def test_nenhum_codigo_usa_os_tetos_de_tempo_removidos():
    """Os tetos antigos saíram do config na #128; um import tardio (dentro de função) só quebraria
    com o Ollama ligado, fora do alcance dos outros testes."""
    from pathlib import Path

    removidos = ("OLLAMA_TIMEOUT", "RISCO_LLM_TIMEOUT", "PRESCRICAO_LLM_TIMEOUT", "TIMEOUT_PDF", "TIMEOUT_VISAO")
    raiz = Path(__file__).resolve().parent.parent / "src"
    usos = [f"{arquivo.relative_to(raiz)}: {nome}" for arquivo in raiz.rglob("*.py")
            for nome in removidos if nome in arquivo.read_text(encoding="utf-8")]
    assert not usos
