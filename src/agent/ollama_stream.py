"""Chamada ao Ollama com streaming e limite de inatividade, sem teto de tempo total (issue #128).

Com `stream: false`, o Ollama só manda bytes no fim da geração, e o tempo limite de leitura do httpx
vira um teto para a resposta inteira: numa GPU em que o modelo não cabe inteiro, a geração passa
do teto e a etapa cai na reserva (regras, léxico, síntese extrativa) sem nenhum erro visível.

Aqui o pedido vai com `stream: true`: o Ollama manda uma linha JSON por pedaço gerado (NDJSON), e o
tempo limite de leitura do httpx vale entre um pedaço e o seguinte. A chamada espera enquanto o
modelo estiver gerando, por mais devagar que seja, e só desiste quando o Ollama fica
`OLLAMA_INATIVIDADE` segundos sem mandar nada (travado, sem memória, fila parada) ou quando a
conexão não abre em `OLLAMA_CONEXAO` segundos (Ollama fora do ar).

O primeiro pedaço só sai depois da carga do modelo e da leitura do prompt, então o limite de
inatividade precisa cobrir essa espera.
"""

import json
from typing import Any, Dict, Optional

import httpx

from src.config import OLLAMA_CONEXAO, OLLAMA_INATIVIDADE


def tempo_limite(inatividade: Optional[float] = None) -> httpx.Timeout:
    """Sem teto total: `read` e `write` valem por pedaço; `connect` e `pool`, para abrir a conexão."""
    espera = OLLAMA_INATIVIDADE if inatividade is None else inatividade
    return httpx.Timeout(connect=OLLAMA_CONEXAO, read=espera, write=espera, pool=OLLAMA_CONEXAO)


def com_streaming(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {**payload, "stream": True}


def juntar_resposta(resposta: Any) -> Dict[str, Any]:
    """Junta as linhas do streaming num objeto com o formato da resposta sem streaming: o conteúdo
    concatenado em `message.content` e os campos da última linha (`done_reason`, contagens de tokens).

    Uma resposta de uma linha só (sem streaming) também é aceita."""
    texto = getattr(resposta, "text", None)
    if not isinstance(texto, str):
        return resposta.json()
    partes = []
    final: Dict[str, Any] = {}
    for linha in texto.splitlines():
        if not linha.strip():
            continue
        dados = json.loads(linha)
        if dados.get("error"):
            raise RuntimeError(f"Ollama: {dados['error']}")
        partes.append((dados.get("message") or {}).get("content") or "")
        final = dados
    mensagem = dict(final.get("message") or {})
    mensagem["content"] = "".join(partes)
    return {**final, "message": mensagem}


def chamar_ollama(base_url: str, payload: Dict[str, Any], inatividade: Optional[float] = None) -> Dict[str, Any]:
    """POST em `/api/chat` com streaming; devolve a resposta inteira, como sem streaming."""
    with httpx.Client(timeout=tempo_limite(inatividade)) as cliente:
        resposta = cliente.post(f"{base_url.rstrip('/')}/api/chat", json=com_streaming(payload))
        resposta.raise_for_status()
        return juntar_resposta(resposta)
