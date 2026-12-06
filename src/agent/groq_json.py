"""Chamada genérica ao Groq que devolve JSON, com ou sem imagem (adendo do ADR 0003).

Só é usada como último degrau da importação de documentos (transcrição de foto e plano alimentar),
quando o Ollama local não responde, `ALLOW_EXTERNAL_LLM=true`, há chave e o pedido traz
`permitir_externo=true`. O chat não passa por aqui. O conteúdo enviado e a resposta nunca vão para
log nem para o Langfuse.
"""

import base64
import json
from typing import Any, Dict, Optional

import httpx

from src.agent.contexto_externo import marcar_limite_externo
from src.config import ALLOW_EXTERNAL_LLM, GROQ_API_KEY, GROQ_BASE_URL, GROQ_MODEL, GROQ_TIMEOUT, GROQ_VISION_MODEL


def externo_liberado() -> bool:
    """`ALLOW_EXTERNAL_LLM` ligado e chave presente (o consentimento do pedido é checado por quem chama)."""
    return bool(ALLOW_EXTERNAL_LLM and GROQ_API_KEY)


class ClienteJsonGroq:
    def __init__(self, modelo: str = GROQ_MODEL, api_key: str = GROQ_API_KEY, base_url: str = GROQ_BASE_URL,
                 timeout: float = GROQ_TIMEOUT, max_tokens: int = 4500) -> None:
        self.modelo, self.api_key, self.base_url = modelo, api_key, base_url.rstrip("/")
        self.timeout, self.max_tokens = timeout, max_tokens

    @classmethod
    def de_visao(cls) -> "ClienteJsonGroq":
        return cls(modelo=GROQ_VISION_MODEL)

    def __call__(self, sistema: str, usuario: str, imagem: Optional[bytes] = None,
                 tipo_imagem: str = "image/jpeg") -> Optional[Dict[str, Any]]:
        conteudo: Any = usuario
        if imagem is not None:
            uri = f"data:{tipo_imagem};base64,{base64.b64encode(imagem).decode()}"
            conteudo = [{"type": "text", "text": usuario}, {"type": "image_url", "image_url": {"url": uri}}]
        corpo = {
            "model": self.modelo, "temperature": 0, "max_completion_tokens": self.max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": conteudo}],
        }
        try:
            resposta = httpx.post(f"{self.base_url}/chat/completions", json=corpo, timeout=self.timeout,
                                  headers={"Authorization": f"Bearer {self.api_key}"})
            resposta.raise_for_status()
            escolha = resposta.json()["choices"][0]
            if escolha.get("finish_reason") != "stop":
                return None
            bruto = json.loads(escolha["message"]["content"])
            return bruto if isinstance(bruto, dict) else None
        except Exception as exc:
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
                marcar_limite_externo()
            return None
