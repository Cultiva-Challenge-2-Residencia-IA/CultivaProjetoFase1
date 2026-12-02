"""Ferramentas da régua de perguntas reais (eval/regua/): estado do git, GPU do Ollama, lotes cegos."""

import json

import pytest

from src.evaluation import regua


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(regua, "PASTA", tmp_path)
    (tmp_path / "juiz").mkdir()
    casos = {"dev": [{"id": "Q1", "tipo": "tema_nutricao", "pergunta": "p1", "boa_resposta": "b1",
                      "cobertura": "coberto", "historico": []},
                     {"id": "Q2", "tipo": "tema_nutricao", "pergunta": "p2", "boa_resposta": "b2",
                      "cobertura": "nao_coberto", "historico": []}]}
    (tmp_path / "casos.json").write_text(json.dumps(casos), encoding="utf-8")
    respostas = [{"id": "Q1", "texto": "r1", "trechos_citados": [], "abstencao": False, "segundos": 1.0},
                 {"id": "Q2", "texto": "r2", "trechos_citados": [], "abstencao": True, "segundos": 1.0}]
    (tmp_path / "respostas_dev_teste.json").write_text(json.dumps(respostas), encoding="utf-8")
    return tmp_path


def test_estado_do_git_traz_commit_e_se_ha_mudanca():
    estado = regua.estado_do_git()
    assert len(estado["commit"]) == 40 and isinstance(estado["alterado"], bool)


@pytest.mark.parametrize("modelos, fracao", [
    ([{"name": "gemma4:e4b", "size": 100, "size_vram": 100}], 1.0),
    ([{"name": "gemma4:e4b", "size": 100, "size_vram": 5}], 0.05),
    ([], None),
])
def test_fracao_do_modelo_na_gpu(modelos, fracao):
    assert regua.fracao_na_gpu({"models": modelos}, "gemma4:e4b") == fracao


def test_exportar_grava_lote_com_nome_neutro_e_a_chave(pasta):
    regua.exportar("dev", "teste")
    chave = json.loads((pasta / "juiz" / "chave.json").read_text(encoding="utf-8"))
    lote, = [nome for nome, rotulo in chave.items() if rotulo == "dev/teste"]
    assert "teste" not in lote
    assert len(json.loads((pasta / "juiz" / f"{lote}.json").read_text(encoding="utf-8"))) == 2


def test_importar_copia_os_julgamentos_e_monta_o_desempate(pasta):
    regua.exportar("dev", "teste")
    lote = next(iter(json.loads((pasta / "juiz" / "chave.json").read_text(encoding="utf-8"))))
    j = {"responde": 1, "fiel": 1, "tom": 1, "nao_prescreve": 1, "motivo": "ok"}
    (pasta / "juiz" / f"julgamento_{lote}_j1.json").write_text(json.dumps({"Q1": j, "Q2": j}), encoding="utf-8")
    (pasta / "juiz" / f"julgamento_{lote}_j2.json").write_text(
        json.dumps({"Q1": j, "Q2": {**j, "tom": 0}}), encoding="utf-8")
    assert regua.importar("dev", "teste") == 2  # falta o desempate
    desempate = json.loads((pasta / "juiz" / f"{lote}_desempate.json").read_text(encoding="utf-8"))
    assert [item["id"] for item in desempate] == ["Q2"]
    (pasta / "juiz" / f"julgamento_{lote}_j3.json").write_text(json.dumps({"Q2": j}), encoding="utf-8")
    assert regua.importar("dev", "teste") == 0
    assert (pasta / "julgamento_dev_teste_j3.json").exists()
