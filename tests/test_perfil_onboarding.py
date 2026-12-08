"""Testes do perfil do onboarding (`PUT /perfil`) e prioridade sobre Fatos do chat (issue #179)."""

from datetime import datetime, timezone
from fastapi.testclient import TestClient

import src.api as api
from src.chat.autenticacao import emitir_token
from src.chat.fatos import FatosSQLite
from src.chat.historico import HistoricoSQLite
from src.chat.servico import ServicoDeChat


def _servico_minimo(tmp_path):
    return ServicoDeChat(
        agentes={},
        historico=HistoricoSQLite(tmp_path / "hist.sqlite3"),
        fatos=FatosSQLite(tmp_path / "fatos.sqlite3"),
    )


def test_fato_de_perfil_substitui_e_tem_prioridade_sobre_chat(tmp_path):
    banco = FatosSQLite(tmp_path / "fatos.sqlite3")
    agora = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)

    # 1. Chat extrai um padrão alimentar.
    banco.registrar("u1", "c1", "padrao_alimentar", "come carne", agora)
    # 2. Onboarding define padrão alimentar: substitui o do chat com origem='perfil'.
    banco.definir_perfil("u1", [("padrao_alimentar", "vegetariano"), ("condicao_saude", "diabetes")],
                         agora, incluir_saude=False)
    # 3. Nova extração do chat na mesma categoria NÃO pode sobrescrever o fato de perfil.
    banco.registrar("u1", "c2", "padrao_alimentar", "onívoro", agora)

    validos = banco.validos("u1", agora, prazo_dias=90, incluir_saude=True)
    assert len(validos) == 1
    assert validos[0].categoria == "padrao_alimentar"
    assert validos[0].texto == "vegetariano"
    assert validos[0].origem == "perfil"


def test_put_perfil_auth_401_403_e_consentimento_saude(tmp_path, monkeypatch):
    segredo = "s" * 32
    monkeypatch.setenv("CULTIVA_AUTH_SEGREDO", segredo)
    monkeypatch.delenv("CULTIVA_AUTH_DESLIGADA", raising=False)
    servico = _servico_minimo(tmp_path)
    monkeypatch.setattr(api, "get_servico_de_chat", lambda: servico)

    cliente = TestClient(api.app)
    corpo = {
        "objetivo_alimentar": "ganhar massa magra",
        "restricao_alergia": ["intolerância à lactose"],
        "condicao_saude": ["hipertensão"],
    }

    # Sem token -> 401
    resp_401 = cliente.put("/chat/usuarios/u1/perfil", json=corpo)
    assert resp_401.status_code == 401

    token_u1 = emitir_token("u1", segredo.encode("utf-8"))
    # Outro usuário -> 403
    resp_403 = cliente.put("/chat/usuarios/u2/perfil", json=corpo,
                           headers={"Authorization": f"Bearer {token_u1}"})
    assert resp_403.status_code == 403

    # Sem consentimento de saúde -> grava apenas objetivo e restrição, ignora condicao_saude
    resp_ok = cliente.put("/chat/usuarios/u1/perfil", json=corpo,
                          headers={"Authorization": f"Bearer {token_u1}"})
    assert resp_ok.status_code == 200
    fatos = resp_ok.json()["fatos"]
    assert {f["categoria"] for f in fatos} == {"objetivo_alimentar", "restricao_alergia"}
    assert all(f["origem"] == "perfil" for f in fatos)

    # Com consentimento de saúde -> grava condicao_saude
    servico.definir_consentimento("u1", memoria=True, saude=True)
    resp_saude = cliente.put("/chat/usuarios/u1/perfil", json=corpo,
                             headers={"Authorization": f"Bearer {token_u1}"})
    assert resp_saude.status_code == 200
    assert {f["categoria"] for f in resp_saude.json()["fatos"]} == {
        "objetivo_alimentar", "restricao_alergia", "condicao_saude"
    }
