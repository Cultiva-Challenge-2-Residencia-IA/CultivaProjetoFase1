"""Métricas do Langfuse e detecção de drift (src/operacao)."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from src.operacao import drift
from src.operacao.langfuse_metricas import ClienteLangfuse, ErroLangfuse, Janela, coletar

FIM = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)


@pytest.fixture
def cfg():
    return drift.carregar_config(Path(__file__).resolve().parents[1] / "eval" / "operacao.toml")["drift"]


def _janela(**campos):
    base = dict(inicio=FIM - timedelta(days=7), fim=FIM, chats=200,
                areas={"chat_nutricao": 100, "chat_saude_fisica": 100},
                tipos={"llm_citacoes_validas": 180, "nao_sei": 20},
                medias={"sintese_extrativa": (0.05, 200), "nao_sei": (0.10, 200), "relevancia_top1": (2.0, 200)},
                geracoes={"gemma4:e4b": {"n": 200, "p95_s": 20.0, "tokens_por_chamada": 800.0, "tokens": 160000.0}})
    return Janela(**{**base, **campos})


def test_psi_de_distribuicoes_iguais_e_zero_e_de_distribuicoes_diferentes_passa_do_limite():
    assert drift.psi({"a": 50, "b": 50}, {"a": 500, "b": 500}) == pytest.approx(0.0)
    assert drift.psi({"a": 50, "b": 50}, {"a": 90, "b": 10}) > 0.2
    assert drift.psi({}, {"a": 1}) == 0.0
    assert drift.psi({"a": 10}, {"b": 10}) > 0.2


def test_sem_mudanca_nao_ha_achado(cfg):
    assert drift.comparar(_janela(), _janela(), cfg) == []


def test_amostra_insuficiente_so_informa(cfg):
    achados = drift.comparar(_janela(chats=5), _janela(), cfg)
    assert [a.gravidade for a in achados] == ["info"] and "Amostra insuficiente" in achados[0].texto


def test_mudanca_de_perguntas_taxas_busca_e_provedor_viram_alertas(cfg):
    atual = _janela(
        areas={"chat_nutricao": 190, "chat_saude_fisica": 10},
        medias={"sintese_extrativa": (0.20, 200), "nao_sei": (0.10, 200), "relevancia_top1": (1.0, 200)},
        geracoes={"gemma4:e4b": {"n": 200, "p95_s": 40.0, "tokens_por_chamada": 800.0, "tokens": 160000.0},
                  "deepseek-flash": {"n": 50, "p95_s": 5.0, "tokens_por_chamada": 500.0, "tokens": 25000.0}})
    texto = " ".join(a.texto for a in drift.comparar(atual, _janela(), cfg))
    assert "por área do chat" in texto
    assert "`sintese_extrativa` foi de 5.0% para 20.0%" in texto
    assert "`nao_sei`" not in texto
    assert "relevancia_top1" in texto
    assert "`gemma4:e4b`: p95 de latência (s) foi de 20.0 para 40.0" in texto
    assert "`deepseek-flash` apareceu" in texto


def test_relatorio_tem_titulo_e_lista_os_achados(cfg):
    atual = _janela(medias={"sintese_extrativa": (0.30, 200)})
    texto = drift.relatorio(drift.comparar(atual, _janela(), cfg), atual, _janela())
    assert texto.startswith("### Drift") and "**alerta**" in texto
    vazio = drift.relatorio([], atual, _janela())
    assert "Nenhuma mudança" in vazio


# --- cliente do Langfuse --------------------------------------------------------------------------------------------

def _cliente(roteador):
    return ClienteLangfuse("https://lf.example", "pk", "sk", http=httpx.Client(transport=httpx.MockTransport(roteador)))


def test_coletar_monta_as_consultas_e_le_a_resposta():
    consultas = []

    def roteador(requisicao: httpx.Request) -> httpx.Response:
        assert requisicao.url.path == "/api/public/v2/metrics"
        assert requisicao.headers["authorization"].startswith("Basic ")
        consulta = json.loads(requisicao.url.params["query"])
        consultas.append(consulta)
        visao, dimensoes = consulta["view"], [d["field"] for d in consulta["dimensions"]]
        if visao == "observations" and dimensoes == []:
            if any(f["column"] == "level" for f in consulta["filters"]):
                return httpx.Response(200, json={"data": [{"count_count": "4"}]})
            return httpx.Response(200, json={"data": [{"count_count": "120", "p95_latency": "30000"}]})
        if visao == "observations" and dimensoes == ["traceName"]:
            return httpx.Response(200, json={"data": [{"traceName": "chat_nutricao", "count_count": "120"}]})
        if visao == "observations":
            return httpx.Response(200, json={"data": [{"providedModelName": "deepseek-flash", "count_count": "10",
                                                       "p95_latency": "2000", "sum_totalTokens": "5000"}]})
        if visao == "scores-numeric":
            return httpx.Response(200, json={"data": [{"name": "sintese_extrativa", "avg_value": "0.1",
                                                       "count_count": "120"}]})
        return httpx.Response(200, json={"data": [
            {"name": "tipo_resposta", "stringValue": "nao_sei", "count_count": "7"},
            {"name": "modelo_usado", "stringValue": "gemma4:e4b", "count_count": "100"}]})

    janela = coletar(_cliente(roteador), FIM - timedelta(hours=24), FIM)
    assert janela.chats == 120 and janela.p95_chat_s == 30.0 and janela.areas == {"chat_nutricao": 120}
    assert janela.media("sintese_extrativa") == 0.1
    assert janela.tipos == {"nao_sei": 7} and janela.modelos_escolhidos == {"gemma4:e4b": 100}
    assert janela.geracoes["deepseek-flash"]["tokens_por_chamada"] == 500.0 and janela.tokens_externos() == 5000
    assert janela.erros_llm == 4 and janela.total_geracoes == 10
    assert all(c["fromTimestamp"].endswith("Z") for c in consultas)
    assert all(any(f.get("value") == "chat_" for f in c["filters"]) for c in consultas if c["view"].startswith("scores"))


def test_erro_da_api_vira_excecao_com_o_motivo():
    cliente = _cliente(lambda r: httpx.Response(400, text="field traceNme not found"))
    with pytest.raises(ErroLangfuse, match="400.*traceNme"):
        coletar(cliente, FIM - timedelta(hours=1), FIM)


def test_cliente_do_ambiente_exige_as_chaves(monkeypatch):
    for nome in ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(nome, raising=False)
    with pytest.raises(ErroLangfuse):
        ClienteLangfuse.do_ambiente()
