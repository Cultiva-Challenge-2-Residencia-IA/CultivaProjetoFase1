"""Roda uma avaliação do repositório com o DeepSeek no lugar do Ollama, e consulta o saldo.

    OLLAMA_BASE_URL=http://127.0.0.1:1 uv run python -m src.evaluation.via_deepseek alerta casos --split dev ...
    uv run python -m src.evaluation.via_deepseek saldo

Vale para avaliações que chamam `ClienteJsonOllama` ou o classificador de risco: com o Ollama sem responder e o
envio externo escolhido, as chamadas caem na reserva, que aqui é o DeepSeek.
"""

import runpy
import sys

import httpx

from src.agent.contexto_externo import ESCOLHEU_EXTERNO, EXTERNO_PERMITIDO
from src.agent.llm_json import ClienteJsonOllama
from src.config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL
from src.evaluation.regua import conferir_deepseek


def saldo() -> str:
    resposta = httpx.get(f"{DEEPSEEK_BASE_URL.rstrip('/')}/user/balance", timeout=20,
                         headers={"Authorization": f"Bearer {DEEPSEEK_API_KEY}"})
    resposta.raise_for_status()
    return next(i["total_balance"] for i in resposta.json()["balance_infos"] if i["currency"] == "USD")


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    modulo, argumentos = sys.argv[1], sys.argv[2:]
    if modulo == "saldo":
        print(saldo())
        return 0
    motivo = conferir_deepseek()
    if motivo:
        print(f"Recusado: {motivo}.", file=sys.stderr)
        return 1
    ESCOLHEU_EXTERNO.set(True)
    EXTERNO_PERMITIDO.set(True)
    # Os scripts conferem se o Ollama responde antes de começar; aqui quem responde é o DeepSeek.
    ClienteJsonOllama.disponivel = lambda self: True
    sys.argv = [f"src.evaluation.{modulo}", *argumentos]
    runpy.run_module(f"src.evaluation.{modulo}", run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
