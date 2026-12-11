"""Envio de mensagens de alerta pelo Telegram (API de bots).

Sem `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`, `enviar` não faz nada e devolve False: o CI, os testes e quem roda
a ferramenta sem as variáveis não mandam mensagem. O token nunca vai para o log nem para a mensagem de erro.
"""

import os
from typing import Optional

import httpx

LIMITE_DO_TELEGRAM = 4000


def enviar(texto: str, *, token: Optional[str] = None, chat_id: Optional[str] = None,
           http: Optional[httpx.Client] = None) -> bool:
    token = token or os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return False
    corpo = {"chat_id": chat_id, "text": texto[:LIMITE_DO_TELEGRAM], "disable_web_page_preview": True}
    cliente = http or httpx.Client(timeout=15)
    try:
        resposta = cliente.post(f"https://api.telegram.org/bot{token}/sendMessage", json=corpo)
        return resposta.status_code == 200
    except httpx.HTTPError as erro:
        print(f"Telegram: falha ao enviar ({type(erro).__name__})")
        return False
    finally:
        if http is None:
            cliente.close()
