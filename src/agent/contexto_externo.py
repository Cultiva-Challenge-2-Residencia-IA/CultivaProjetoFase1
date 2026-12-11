"""Contexto do pedido de chat para o uso do Groq como reserva do Ollama (ADR 0003, adendo de 2026-12-06).

Variáveis de contexto, porque o serviço do chat as copia para as threads das áreas e elas chegam às chamadas
de LLM sem passar parâmetro por cada camada. O padrão é o do produto sem chat: sem reserva e sem exigir LLM.
"""

from contextvars import ContextVar
from typing import Dict, Optional

# Sem LLM, o chat não responde com a síntese extrativa (levanta IaIndisponivel em src/agent/llm_client.py).
EXIGE_LLM: ContextVar[bool] = ContextVar("exige_llm", default=False)
# O Usuário consentiu o envio ao Groq, se o Ollama estiver fora, neste pedido.
EXTERNO_PERMITIDO: ContextVar[bool] = ContextVar("externo_permitido", default=False)
# A pessoa escolheu o modelo externo nesta mensagem (adendo ao ADR 0003): o provedor é o da escolha, e não o
# da reserva do Ollama.
ESCOLHEU_EXTERNO: ContextVar[bool] = ContextVar("escolheu_externo", default=False)
# Estado do pedido (um dicionário novo por pedido do chat, compartilhado com as threads das áreas): o Groq
# respondeu 429, limite de uso do provedor, e a mensagem ao Usuário precisa dizer isso.
LIMITE_EXTERNO: ContextVar[Optional[Dict[str, bool]]] = ContextVar("limite_externo", default=None)


def marcar_limite_externo() -> None:
    estado = LIMITE_EXTERNO.get()
    if estado is not None:
        estado["atingido"] = True


def limite_externo_atingido() -> bool:
    estado = LIMITE_EXTERNO.get()
    return bool(estado and estado.get("atingido"))
