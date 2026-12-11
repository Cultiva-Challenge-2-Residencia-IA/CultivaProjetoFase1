"""Log de acesso estruturado e score de relevância do melhor Trecho."""

import contextlib
import json
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.operacao.acesso import RegistroDeAcesso


def _app():
    app = FastAPI()

    @app.get("/chat/usuarios/{usuario_id}/fatos")
    def fatos(usuario_id: str):
        return {"ok": True}

    @app.get("/health")
    def saude():
        return {"status": "ok"}

    app.add_middleware(RegistroDeAcesso)
    return app


def _ligar_captura(caplog, monkeypatch):
    app = _app()
    monkeypatch.setattr(logging.getLogger("cultiva.acesso"), "propagate", True)
    caplog.set_level(logging.INFO, logger="cultiva.acesso")
    return TestClient(app)


def test_loga_o_modelo_da_rota_sem_o_id_do_usuario(caplog, monkeypatch):
    resposta = _ligar_captura(caplog, monkeypatch).get("/chat/usuarios/usuario-secreto-123/fatos?q=dado-pessoal")
    linha = json.loads(caplog.records[-1].getMessage())
    assert linha["rota"] == "/chat/usuarios/{usuario_id}/fatos" and linha["status"] == 200
    assert linha["id"] == resposta.headers["x-request-id"]
    assert "usuario-secreto-123" not in caplog.text and "dado-pessoal" not in caplog.text


def test_health_nao_entra_no_log(caplog, monkeypatch):
    cliente = _ligar_captura(caplog, monkeypatch)
    antes = len(caplog.records)
    assert cliente.get("/health").status_code == 200
    assert len(caplog.records) == antes


def test_busca_grava_a_relevancia_do_melhor_trecho_como_score(monkeypatch):
    from src.agents.nutricao import grafo
    from src.agent import consultant_baseline as cb

    scores = []

    class Obs:
        def update(self, **kwargs):
            pass

        def score_trace(self, **kwargs):
            scores.append(kwargs)

    @contextlib.contextmanager
    def observacao_falsa(nome, tipo="span", **kwargs):
        yield Obs()

    monkeypatch.setattr(grafo, "observacao", observacao_falsa)
    monkeypatch.setattr(cb, "observacao", observacao_falsa)
    cb.NutritionConsultantBaseline(enable_ollama=False).consult("Quais alimentos são fontes de fibra?")
    top1 = [s for s in scores if s["name"] == "relevancia_top1"]
    assert top1 and isinstance(top1[0]["value"], float) and top1[0]["data_type"] == "NUMERIC"
