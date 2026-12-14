"""Regressão do chat sem LLM real (issue #137): casos em tests/dados/regressao_chat.json.

Cada caso passa pelo `ServicoDeChat.enviar`, como na interface: portões, conversa social, reescrita,
roteamento, agentes, Sincronizador e redação final. Os Agentes de área e o LLM são falsos, com saídas
fixas; a qualidade das respostas com o LLM de verdade fica na régua (eval/regua/).
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from src.chat.historico import HistoricoSQLite
from src.chat.servico import CHAT_GERAL, ServicoDeChat
from src.models.schemas import ConsultantResponse
from src.orquestrador.reescrita import SISTEMA_REESCRITA, Mensagem
from src.orquestrador.redator import SISTEMA_REDACAO
from src.orquestrador.roteamento import AREA_ESTUDOS, AREA_NUTRICAO, AREA_SAUDE_FISICA

CASOS = json.loads((Path(__file__).parent / "dados" / "regressao_chat.json").read_text(encoding="utf-8"))["casos"]
CHATS = {
    "geral": CHAT_GERAL,
    "nutricao": AREA_NUTRICAO,
    "saude_fisica": AREA_SAUDE_FISICA,
    "estudos": AREA_ESTUDOS,
}
TIPOS_FIXOS = {"risco", "alerta", "conversa", "prompt_injection", "fora_das_areas", "outra_area"}


class AgenteDoCaso:
    def __init__(self, area: str, config: Dict[str, Any]):
        self.area = area
        self.config = config
        self.chamadas: List[str] = []

    def responder(self, pergunta: str, top_k: int, consultas_extras: List[str],
                  historico: List[Mensagem], fatos=()) -> ConsultantResponse:
        self.chamadas.append(pergunta)
        return ConsultantResponse(
            response_id=f"r-{self.area}-{len(self.chamadas)}", original_query=pergunta, effective_query=pergunta,
            guardrail_triggered=self.config.get("guardrail_triggered", False),
            intent_category=self.config.get("intent_category", "SAFE_EVIDENCE_QUERY"),
            evidence_summary=self.config.get("texto", f"Resposta de {self.area}."), physiological_mechanism="",
            protocol_findings="", evidence_grade="N/A", corpus_version="c", prompt_version="p", model_version="m",
            fontes_version="f", abstencao=self.config.get("abstencao", False),
            fundamentacao_status=self.config.get("fundamentacao_status"),
        )


class LLMDoCaso:
    """Devolve as saídas fixas do caso e guarda o Histórico que a reescrita recebeu em cada chamada."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.historicos_da_reescrita: List[str] = []

    def __call__(self, sistema: str, usuario: str) -> Optional[dict]:
        if sistema.startswith(SISTEMA_REESCRITA[:60]):
            self.historicos_da_reescrita.append(json.loads(usuario).get("historico", ""))
            return self.config.get("reescrita")
        if sistema == SISTEMA_REDACAO:
            return self.config.get("redacao")
        return None


def _parametros():
    for caso in CASOS:
        marcas = []
        if caso.get("pendente"):
            marcas.append(pytest.mark.xfail(strict=True, raises=AssertionError, reason=f"conserto na issue #{caso['pendente']}, ainda fora da main"))
        yield pytest.param(caso, id=caso["id"], marks=marcas)


@pytest.mark.parametrize("caso", list(_parametros()))
def test_regressao_do_chat(tmp_path, caso):
    areas_ativas = (AREA_NUTRICAO, AREA_SAUDE_FISICA) if caso.get("sem_estudos") else (
        AREA_NUTRICAO, AREA_SAUDE_FISICA, AREA_ESTUDOS
    )
    agentes = {a: AgenteDoCaso(a, caso.get("agente", {})) for a in areas_ativas}
    llm = LLMDoCaso(caso["llm"]) if "llm" in caso else None
    servico = ServicoDeChat(agentes=agentes, historico=HistoricoSQLite(tmp_path / "c.sqlite3"), llm=llm)
    chat = CHATS[caso["chat"]]

    fixas_anteriores: List[str] = []
    for mensagem in caso["turnos"][:-1]:
        anterior = servico.enviar(chat, "u1", "c1", mensagem)
        if anterior.tipo in TIPOS_FIXOS:
            fixas_anteriores.append(anterior.texto)
    for agente in agentes.values():
        agente.chamadas.clear()
    if llm is not None:
        llm.historicos_da_reescrita.clear()
    resposta = servico.enviar(chat, "u1", "c1", caso["turnos"][-1])

    esperado = caso["esperado"]
    if "tipo" in esperado:
        assert resposta.tipo == esperado["tipo"]
    if "areas" in esperado:
        assert sorted(resposta.areas) == sorted(esperado["areas"])
    if "agentes" in esperado:
        assert sorted(a for a, ag in agentes.items() if ag.chamadas) == sorted(esperado["agentes"])
    if "redacao" in esperado:
        assert resposta.redacao == esperado["redacao"]
    for trecho in esperado.get("texto_contem", []):
        assert trecho in resposta.texto
    for trecho in esperado.get("texto_nao_contem", []):
        assert trecho not in resposta.texto

    if any(k.startswith("reescrita_") for k in esperado):
        assert llm is not None and llm.historicos_da_reescrita, "o caso precisa chegar à reescrita com LLM"
        historico = llm.historicos_da_reescrita[-1]
        for trecho in esperado.get("reescrita_contem", []):
            assert trecho in historico
        for trecho in esperado.get("reescrita_nao_contem", []):
            assert trecho not in historico
        if esperado.get("reescrita_sem_mensagens_fixas"):
            assert fixas_anteriores, "o caso precisa ter uma mensagem fixa antes do último turno"
            for fixa in fixas_anteriores:
                assert fixa[:30] not in historico  # o Histórico pode vir encurtado


def test_ids_dos_casos_sao_unicos():
    ids = [c["id"] for c in CASOS]
    assert len(ids) == len(set(ids))
