"""Leitura das métricas de produção pela API de métricas v2 do Langfuse (`GET /api/public/v2/metrics`).

É a fonte dos alertas por limite (`limites.py`) e da detecção de drift (`drift.py`). Só lê agregados (contagens,
médias, percentis): nenhum texto de conversa passa por aqui. Os nomes de visões, medidas e dimensões seguem a
documentação do Langfuse (https://langfuse.com/docs/metrics/features/metrics-api); se um deles estiver errado, a
API devolve erro e `ErroLangfuse` o mostra com o corpo da resposta, em vez de um número falso.

Variáveis: `LANGFUSE_BASE_URL`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` (as chaves do projeto de produção) e,
opcionalmente, `LANGFUSE_FILTRO_AMBIENTE` para olhar só um `environment` (por exemplo, o de produção).
O `latency` do Langfuse vem em milissegundos.
"""

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

PREFIXO_DOS_CHATS = "chat_"
SCORES_NUMERICOS = (
    "citacoes_validas", "sintese_extrativa", "nao_sei", "risco_acionado", "prompt_injection", "guardrail_lei_8234",
    "lacuna_relevancia", "lacuna_evidencia", "relevancia_top1", "resposta_incorreta", "guardrail_saida_alterou",
)
SCORES_CATEGORICOS = ("tipo_resposta", "modelo_usado")


class ErroLangfuse(RuntimeError):
    pass


def formatar(momento: datetime) -> str:
    return momento.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _numero(valor: Any) -> Optional[float]:
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


@dataclass
class Janela:
    inicio: datetime
    fim: datetime
    chats: int = 0
    p95_chat_s: Optional[float] = None
    areas: Dict[str, int] = field(default_factory=dict)
    tipos: Dict[str, int] = field(default_factory=dict)
    modelos_escolhidos: Dict[str, int] = field(default_factory=dict)
    # score -> (média, quantidade de traces com o score)
    medias: Dict[str, Tuple[float, int]] = field(default_factory=dict)
    # modelo -> {"n", "p95_s", "tokens_por_chamada", "tokens"}
    geracoes: Dict[str, Dict[str, float]] = field(default_factory=dict)
    erros_llm: int = 0
    total_geracoes: int = 0

    def media(self, nome: str) -> Optional[float]:
        return self.medias[nome][0] if nome in self.medias else None

    def tokens_externos(self) -> int:
        return int(sum(g["tokens"] for modelo, g in self.geracoes.items() if "deepseek" in modelo.lower()))


class ClienteLangfuse:
    def __init__(self, base_url: str, chave_publica: str, chave_secreta: str,
                 http: Optional[httpx.Client] = None) -> None:
        self.base_url = base_url.rstrip("/")
        self._http = http or httpx.Client(timeout=60)
        self._auth = (chave_publica, chave_secreta)

    @classmethod
    def do_ambiente(cls) -> "ClienteLangfuse":
        base = os.getenv("LANGFUSE_BASE_URL", "").strip()
        publica = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
        secreta = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
        if not (base and publica and secreta):
            raise ErroLangfuse("defina LANGFUSE_BASE_URL, LANGFUSE_PUBLIC_KEY e LANGFUSE_SECRET_KEY")
        return cls(base, publica, secreta)

    def consultar(self, consulta: Dict[str, Any]) -> List[Dict[str, Any]]:
        try:
            resposta = self._http.get(f"{self.base_url}/api/public/v2/metrics",
                                      params={"query": json.dumps(consulta)}, auth=self._auth)
        except httpx.HTTPError as erro:
            raise ErroLangfuse(f"sem resposta do Langfuse ({type(erro).__name__})") from erro
        if resposta.status_code != 200:
            raise ErroLangfuse(f"Langfuse respondeu {resposta.status_code}: {resposta.text[:300]}")
        return list(resposta.json().get("data", []))


def _filtro_ambiente() -> List[Dict[str, Any]]:
    ambiente = os.getenv("LANGFUSE_FILTRO_AMBIENTE", "").strip()
    if not ambiente:
        return []
    return [{"column": "environment", "operator": "any of", "value": [ambiente], "type": "stringOptions"}]


def _base(visao: str, janela: Janela, metricas: List[Dict[str, str]], dimensoes: List[str],
          filtros: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "view": visao,
        "metrics": metricas,
        "dimensions": [{"field": d} for d in dimensoes],
        "filters": filtros + _filtro_ambiente(),
        "fromTimestamp": formatar(janela.inicio),
        "toTimestamp": formatar(janela.fim),
        "config": {"row_limit": 1000},
    }


def _so_chats() -> List[Dict[str, Any]]:
    return [{"column": "traceName", "operator": "starts with", "value": PREFIXO_DOS_CHATS, "type": "string"}]


def _por_nome(nomes: Tuple[str, ...]) -> Dict[str, Any]:
    return {"column": "name", "operator": "any of", "value": list(nomes), "type": "stringOptions"}


def coletar(cliente: ClienteLangfuse, inicio: datetime, fim: datetime) -> Janela:
    """Métricas dos chats entre `inicio` e `fim`. Só traces `chat_*`: os experimentos têm outro nome de trace."""
    janela = Janela(inicio=inicio, fim=fim)
    raiz = [{"column": "isRootObservation", "operator": "=", "value": True, "type": "boolean"}] + _so_chats()

    geral = cliente.consultar(_base("observations", janela, [
        {"measure": "count", "aggregation": "count"}, {"measure": "latency", "aggregation": "p95"}], [], raiz))
    if geral:
        janela.chats = int(_numero(geral[0].get("count_count")) or 0)
        p95 = _numero(geral[0].get("p95_latency"))
        janela.p95_chat_s = p95 / 1000 if p95 is not None else None

    for linha in cliente.consultar(_base("observations", janela, [{"measure": "count", "aggregation": "count"}],
                                         ["traceName"], raiz)):
        janela.areas[str(linha.get("traceName"))] = int(_numero(linha.get("count_count")) or 0)

    for linha in cliente.consultar(_base("scores-numeric", janela, [
            {"measure": "value", "aggregation": "avg"}, {"measure": "count", "aggregation": "count"}], ["name"],
            [_por_nome(SCORES_NUMERICOS)] + _so_chats())):
        media = _numero(linha.get("avg_value"))
        if media is not None:
            janela.medias[str(linha.get("name"))] = (media, int(_numero(linha.get("count_count")) or 0))

    for linha in cliente.consultar(_base("scores-categorical", janela, [{"measure": "count", "aggregation": "count"}],
                                         ["name", "stringValue"], [_por_nome(SCORES_CATEGORICOS)] + _so_chats())):
        contagem = int(_numero(linha.get("count_count")) or 0)
        alvo = janela.tipos if linha.get("name") == "tipo_resposta" else janela.modelos_escolhidos
        alvo[str(linha.get("stringValue"))] = contagem

    geracao = [{"column": "type", "operator": "any of", "value": ["GENERATION"], "type": "stringOptions"}]
    for linha in cliente.consultar(_base("observations", janela, [
            {"measure": "count", "aggregation": "count"}, {"measure": "latency", "aggregation": "p95"},
            {"measure": "totalTokens", "aggregation": "sum"}], ["providedModelName"], geracao)):
        n = int(_numero(linha.get("count_count")) or 0)
        tokens = _numero(linha.get("sum_totalTokens")) or 0.0
        p95 = _numero(linha.get("p95_latency"))
        janela.geracoes[str(linha.get("providedModelName"))] = {
            "n": n, "tokens": tokens, "tokens_por_chamada": tokens / n if n else 0.0,
            "p95_s": p95 / 1000 if p95 is not None else 0.0}
        janela.total_geracoes += n

    erros = cliente.consultar(_base("observations", janela, [{"measure": "count", "aggregation": "count"}], [],
                                    geracao + [{"column": "level", "operator": "any of", "value": ["ERROR"],
                                                "type": "stringOptions"}]))
    janela.erros_llm = int(_numero(erros[0].get("count_count")) or 0) if erros else 0
    return janela
