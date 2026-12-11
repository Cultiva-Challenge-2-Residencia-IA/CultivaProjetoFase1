"""Estado dos alertas, limites de produção, vigia e envio pelo Telegram (src/operacao)."""

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from src.operacao import limites, telegram, vigia
from src.operacao.estado import EstadoDosAlertas
from src.operacao.langfuse_metricas import Janela

AGORA = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)


# --- estado -------------------------------------------------------------------------------------------------------

def test_alerta_so_depois_das_falhas_seguidas_e_nao_repete():
    estado = EstadoDosAlertas()
    assert estado.atualizar({"api": "fora"}, falhas_para_alertar=2) == ([], [])
    novos, resolvidos = estado.atualizar({"api": "fora"}, falhas_para_alertar=2)
    assert novos == ["ALERTA: fora"] and resolvidos == []
    assert estado.atualizar({"api": "fora"}, falhas_para_alertar=2) == ([], [])


def test_falha_isolada_zera_a_contagem():
    estado = EstadoDosAlertas()
    estado.atualizar({"api": "fora"}, falhas_para_alertar=2)
    estado.atualizar({"api": None}, falhas_para_alertar=2)
    assert estado.atualizar({"api": "fora"}, falhas_para_alertar=2) == ([], [])


def test_normalizacao_avisa_uma_vez():
    estado = EstadoDosAlertas()
    estado.atualizar({"api": "fora"})
    _, resolvidos = estado.atualizar({"api": None})
    assert resolvidos == ["Normalizado: fora"]
    assert estado.atualizar({"api": None}) == ([], [])


def test_estado_persiste_entre_execucoes(tmp_path):
    caminho = tmp_path / "estado.json"
    primeiro = EstadoDosAlertas()
    primeiro.atualizar({"api": "fora"})
    primeiro.salvar(caminho)
    segundo = EstadoDosAlertas.carregar(caminho)
    assert segundo.atualizar({"api": "fora"}) == ([], [])
    caminho.write_text("isto não é json")
    assert EstadoDosAlertas.carregar(caminho).ativos == {}


# --- limites ------------------------------------------------------------------------------------------------------

@pytest.fixture
def cfg():
    config = limites.carregar_config(Path(__file__).resolve().parents[1] / "eval" / "operacao.toml")
    return {**config["limites"]}


def _janela(**campos):
    base = dict(inicio=AGORA, fim=AGORA, chats=100)
    return Janela(**{**base, **campos})


def test_config_real_traz_todos_os_limites_usados(cfg):
    for chave in ("janela_horas", "amostra_minima", "p95_chat_segundos", "taxa_sintese_extrativa",
                  "taxa_erros_llm", "tokens_deepseek_por_janela", "respostas_incorretas_maximo"):
        assert chave in cfg


def test_tudo_dentro_dos_limites_nao_alerta(cfg):
    janela = _janela(p95_chat_s=20.0, medias={"sintese_extrativa": (0.05, 100)}, total_geracoes=200, erros_llm=2)
    assert not any(limites.avaliar(janela, cfg).values())


def test_cada_limite_estourado_gera_seu_alerta(cfg):
    janela = _janela(
        p95_chat_s=90.0, medias={"sintese_extrativa": (0.5, 100), "resposta_incorreta": (0.02, 100)},
        total_geracoes=100, erros_llm=30,
        geracoes={"deepseek-flash": {"n": 10, "tokens": 3_000_000, "tokens_por_chamada": 1.0, "p95_s": 1.0}})
    problemas = {k: v for k, v in limites.avaliar(janela, cfg).items() if v}
    assert set(problemas) == {"p95_chat", "sintese_extrativa", "erros_llm", "tokens_deepseek", "resposta_incorreta"}
    assert "2 resposta(s)" in problemas["resposta_incorreta"]


def test_amostra_pequena_nao_dispara_taxa_nem_percentil(cfg):
    janela = _janela(chats=3, p95_chat_s=500.0, medias={"sintese_extrativa": (1.0, 3)}, total_geracoes=3, erros_llm=3)
    assert not any(limites.avaliar(janela, cfg).values())


def test_resumo_lista_os_alertas_abertos(cfg):
    janela = _janela(p95_chat_s=90.0)
    texto = limites.resumo(janela, limites.avaliar(janela, cfg))
    assert "p95 do chat em 90 s" in texto and "| Chats | 100 |" in texto


# --- Telegram -----------------------------------------------------------------------------------------------------

def test_telegram_sem_credenciais_nao_faz_nada(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    assert telegram.enviar("oi") is False


def test_telegram_envia_para_o_chat_e_corta_texto_longo():
    chamadas = []

    def tratar(requisicao: httpx.Request) -> httpx.Response:
        chamadas.append(requisicao)
        return httpx.Response(200, json={"ok": True})

    cliente = httpx.Client(transport=httpx.MockTransport(tratar))
    assert telegram.enviar("x" * 9000, token="T0K", chat_id="42", http=cliente) is True
    assert chamadas[0].url.path == "/botT0K/sendMessage"
    corpo = chamadas[0].read().decode()
    assert '"chat_id":"42"' in corpo.replace(" ", "") and len(corpo) < 4300


def test_telegram_falha_de_rede_nao_vaza_o_token(capsys):
    def quebrar(requisicao: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem rede em https://api.telegram.org/botSEGREDO/sendMessage")

    cliente = httpx.Client(transport=httpx.MockTransport(quebrar))
    assert telegram.enviar("oi", token="SEGREDO", chat_id="1", http=cliente) is False
    assert "SEGREDO" not in capsys.readouterr().out


# --- vigia --------------------------------------------------------------------------------------------------------

def _http(roteador):
    return httpx.Client(transport=httpx.MockTransport(roteador))


def test_api_fora_e_ollama_fora_sao_separados():
    ok = _http(lambda r: httpx.Response(200, json={"status": "ok", "ollama_available": True}))
    assert vigia.verificar_api(ok, "http://api") == {"api": None, "ollama": None}
    sem_ollama = _http(lambda r: httpx.Response(200, json={"ollama_available": False}))
    resultado = vigia.verificar_api(sem_ollama, "http://api")
    assert resultado["api"] is None and "Ollama" in resultado["ollama"]
    quebrado = _http(lambda r: httpx.Response(500))
    assert vigia.verificar_api(quebrado, "http://api") == {"api": "A API respondeu 500 em /health", "ollama": None}

    def sem_resposta(r):
        raise httpx.ConnectError("recusou")

    resultado = vigia.verificar_api(_http(sem_resposta), "http://api")
    assert resultado["api"] == "A API não respondeu em /health" and resultado["ollama"] is None


def test_saldo_do_deepseek():
    def saldo(total, disponivel=True):
        return _http(lambda r: httpx.Response(200, json={
            "is_available": disponivel, "balance_infos": [{"currency": "USD", "total_balance": total}]}))

    assert vigia.verificar_saldo(saldo("10.00"), "k", "https://d", 2.0) is None
    assert "baixo" in vigia.verificar_saldo(saldo("1.50"), "k", "https://d", 2.0)
    assert "acabou" in vigia.verificar_saldo(saldo("0.00", disponivel=False), "k", "https://d", 2.0)
    assert vigia.verificar_saldo(saldo("0.00"), "", "https://d", 2.0) is None
    erro = vigia.verificar_saldo(_http(lambda r: httpx.Response(401)), "k", "https://d", 2.0)
    assert "HTTP 401" in erro


def test_saldo_envia_a_chave_so_no_cabecalho():
    vistas = []
    cliente = _http(lambda r: (vistas.append(r), httpx.Response(200, json={"is_available": True}))[1])
    vigia.verificar_saldo(cliente, "chave-secreta", "https://d", 2.0)
    assert vistas[0].headers["authorization"] == "Bearer chave-secreta"
    assert "chave-secreta" not in str(vistas[0].url)


def test_ciclo_alerta_so_na_segunda_falha_e_avisa_o_healthchecks(tmp_path, monkeypatch):
    enviadas, pings = [], []
    monkeypatch.setattr(vigia, "enviar", lambda texto, **kw: enviadas.append(texto) or True)
    monkeypatch.setenv("HEALTHCHECKS_URL", "https://hc/ping")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("VIGIA_DISCO", str(tmp_path))
    monkeypatch.setattr(vigia, "memoria_disponivel_mb", lambda *a, **k: 4000.0)

    def roteador(requisicao):
        if requisicao.url.host == "hc":
            pings.append(1)
            return httpx.Response(200)
        return httpx.Response(503)

    estado = tmp_path / "vigia.json"
    with _http(roteador) as http:
        assert vigia.ciclo(http, estado, falhas=2) == []
        assert len(vigia.ciclo(http, estado, falhas=2)) == 1
        assert vigia.ciclo(http, estado, falhas=2) == []
    assert len(enviadas) == 1 and "503" in enviadas[0] and len(pings) == 3


def test_maquina_alerta_disco_cheio_e_pouca_memoria(monkeypatch, tmp_path):
    monkeypatch.setattr(vigia.shutil, "disk_usage", lambda caminho: SimpleNamespace(total=100, used=90, free=10))
    monkeypatch.setattr(vigia, "memoria_disponivel_mb", lambda *a, **k: 100.0)
    resultado = vigia.verificar_maquina(str(tmp_path))
    assert "90%" in resultado["disco"] and "100 MB" in resultado["memoria"]
