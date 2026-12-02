"""Portões de saúde antes de qualquer agente: risco (RF-IA03) e sinal de alerta (issues #9, #48, #99, #143).

Uma função só para os chats e para a pergunta sobre PDF ou foto, na mesma ordem:

- sem a camada LLM de alerta (`CULTIVA_ALERTA_LLM` desligada, ou sem LLM): léxico de risco → camada LLM
  do risco → léxico de alerta, como até a #143;
- com ela: léxico de risco → léxico de alerta → camada LLM, que devolve risco ou alerta numa chamada só.

O léxico de risco vem sempre primeiro, e risco e alerta na mesma mensagem ficam com o acolhimento,
que já traz a linha do SAMU (proposta da #143, `eval/alerta/criterios.md`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional

from src.guardrails.alerta import detectar_sinal_de_alerta
from src.guardrails.risco.classificador_llm import CATEGORIA_ALERTA
from src.guardrails.risco.detector import detectar_risco


@dataclass(frozen=True)
class PortaoDeSaude:
    tipo: Optional[str] = None  # "risco", "alerta" ou None
    nomes: List[str] = field(default_factory=list)  # categorias de risco ou sinais de alerta
    camada: Optional[str] = None  # "lexico" ou "llm"
    status_llm: Optional[str] = None  # None (não consultado), "ok" ou "falhou"


def _com_alerta(risco_llm: Any) -> bool:
    # `is True`: dublês de teste (MagicMock) devolvem um objeto verdadeiro para qualquer atributo.
    return risco_llm is not None and getattr(risco_llm, "com_alerta", False) is True


def avaliar_portoes_de_saude(texto: str, risco_llm: Any = None) -> PortaoDeSaude:
    """Risco ou sinal de alerta na mensagem; `PortaoDeSaude()` (tipo None) quando nenhum aciona."""
    risco = detectar_risco(texto)
    if risco.risco:
        return PortaoDeSaude("risco", list(risco.categorias), "lexico")
    com_alerta = _com_alerta(risco_llm)
    if com_alerta:
        sinais = detectar_sinal_de_alerta(texto)
        if sinais:
            return PortaoDeSaude("alerta", sinais, "lexico")
    status = None
    if risco_llm is not None:
        resultado = risco_llm.classificar(texto)
        status = "falhou" if resultado is None else "ok"
        if resultado is not None and resultado.risco:
            return PortaoDeSaude("risco", list(resultado.categorias), "llm", status)
        if com_alerta and resultado is not None and getattr(resultado, "alerta", False) is True:
            return PortaoDeSaude("alerta", [CATEGORIA_ALERTA], "llm", status)
    if not com_alerta:
        sinais = detectar_sinal_de_alerta(texto)
        if sinais:
            return PortaoDeSaude("alerta", sinais, "lexico", status)
    return PortaoDeSaude(status_llm=status)
