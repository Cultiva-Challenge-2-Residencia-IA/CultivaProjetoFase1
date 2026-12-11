"""Log de acesso estruturado da API: uma linha JSON por pedido, sem texto de conversa.

Middleware ASGI puro (não usa o BaseHTTPMiddleware, que interfere em respostas em fluxo). Cada linha leva o id do
pedido (também devolvido no cabeçalho `X-Request-ID`, para casar o relato de uma pessoa com o log), o método, a rota,
o status e a duração em milissegundos. A rota é o modelo da rota (`/chat/{chat}`), e não o caminho com os ids de
Usuário, e o corpo, os cabeçalhos e os parâmetros nunca são registrados. `/health` e `/chat/status` ficam de fora:
são consultados de minuto em minuto pelo Docker e pelo App e afogariam o resto.
"""

import json
import logging
import sys
import time
import uuid
from typing import Any, Awaitable, Callable, Dict, MutableMapping

CAMINHOS_SILENCIOSOS = {"/health", "/chat/status"}
registro = logging.getLogger("cultiva.acesso")

Mensagem = MutableMapping[str, Any]


def _configurar_registro() -> None:
    if registro.handlers:
        return
    manipulador = logging.StreamHandler(sys.stdout)
    manipulador.setFormatter(logging.Formatter("%(message)s"))
    registro.addHandler(manipulador)
    registro.setLevel(logging.INFO)
    registro.propagate = False


_configurar_registro()


class RegistroDeAcesso:
    def __init__(self, app: Callable[..., Awaitable[None]]) -> None:
        self.app = app

    async def __call__(self, scope: Dict[str, Any], receive: Callable[[], Awaitable[Mensagem]],
                       send: Callable[[Mensagem], Awaitable[None]]) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        id_do_pedido = uuid.uuid4().hex[:12]
        inicio = time.perf_counter()
        status = 500

        async def enviar(mensagem: Mensagem) -> None:
            nonlocal status
            if mensagem["type"] == "http.response.start":
                status = mensagem["status"]
                mensagem["headers"] = list(mensagem.get("headers", [])) + [
                    (b"x-request-id", id_do_pedido.encode("ascii"))]
            await send(mensagem)

        try:
            await self.app(scope, receive, enviar)
        finally:
            caminho = scope.get("path", "")
            if caminho not in CAMINHOS_SILENCIOSOS:
                rota = getattr(scope.get("route"), "path", None) or "(sem rota)"
                registro.info(json.dumps({
                    "evento": "acesso", "id": id_do_pedido, "metodo": scope.get("method"), "rota": rota,
                    "status": status, "ms": round((time.perf_counter() - inicio) * 1000)}, ensure_ascii=False))
