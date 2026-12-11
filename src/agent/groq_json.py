"""Chamada genérica ao Groq que devolve JSON, com ou sem imagem (adendo do ADR 0003).

É o último degrau da importação de documentos (transcrição de foto e plano alimentar) e a reserva das
chamadas auxiliares do chat (reescrita, Sincronizador, avaliadores): só quando o Ollama local não
responde, `ALLOW_EXTERNAL_LLM=true`, há chave e o pedido traz `permitir_externo=true`.

Langfuse: a importação de documentos não abre observação (a imagem e o texto do documento nunca vão ao
Langfuse). As chamadas do chat passam `nome` e abrem a generation `<nome>_groq`, com o mesmo critério
da síntese: prompt e resposta só com o consentimento do texto do Usuário (`texto_permitido`) e sempre
com a máscara do SDK; sem ele, só modelo, tokens, nível e status. Nenhum conteúdo vai para log.
"""

import base64
import json
from typing import Any, Dict, Optional

import httpx

from src.agent.contexto_externo import ESCOLHEU_EXTERNO, EXTERNO_PERMITIDO, marcar_limite_externo
from src.observabilidade import observacao
from src.config import (ALLOW_EXTERNAL_LLM, DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL, DEEPSEEK_TIMEOUT,
                        GROQ_API_KEY, GROQ_BASE_URL, GROQ_MODEL, GROQ_TIMEOUT, GROQ_VISION_MODEL)


def modelo_externo_escolhivel() -> bool:
    """O App pode oferecer a escolha do modelo externo: envio liberado e chave do provedor presente."""
    return bool(ALLOW_EXTERNAL_LLM and DEEPSEEK_API_KEY)


def externo_liberado() -> bool:
    """`ALLOW_EXTERNAL_LLM` ligado e chave do provedor deste pedido presente (o consentimento é checado por
    quem chama)."""
    if ESCOLHEU_EXTERNO.get():
        return modelo_externo_escolhivel()
    return bool(ALLOW_EXTERNAL_LLM and GROQ_API_KEY)


def sem_raciocinio(base_url: str) -> Dict[str, Any]:
    """DeepSeek: sem o raciocínio, que triplica os tokens e o tempo."""
    return {"thinking": {"type": "disabled"}} if "deepseek" in base_url else {}


def reserva_do_groq_pronta() -> bool:
    """O Groq assume se o Ollama falhar: o pedido traz o consentimento e o ambiente liberou o envio."""
    return bool(EXTERNO_PERMITIDO.get() and externo_liberado())


class ClienteJsonGroq:
    def __init__(self, modelo: Optional[str] = None, api_key: Optional[str] = None, base_url: Optional[str] = None,
                 timeout: Optional[float] = None, max_tokens: int = 4500, nome: Optional[str] = None) -> None:
        escolhido = ESCOLHEU_EXTERNO.get()
        self.modelo = modelo or (DEEPSEEK_MODEL if escolhido else GROQ_MODEL)
        self.api_key = api_key if api_key is not None else (DEEPSEEK_API_KEY if escolhido else GROQ_API_KEY)
        self.base_url = (base_url or (DEEPSEEK_BASE_URL if escolhido else GROQ_BASE_URL)).rstrip("/")
        self.timeout = timeout or (DEEPSEEK_TIMEOUT if escolhido else GROQ_TIMEOUT)
        self.max_tokens = max_tokens
        # Com `nome`, a chamada abre a generation `<nome>_groq` no Langfuse (chamadas auxiliares do chat).
        self.nome = nome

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
            **sem_raciocinio(self.base_url),
        }
        if self.nome is None:
            return self._enviar(corpo, None)
        with observacao(f"{self.nome}_groq", tipo="generation", model=self.modelo, input=corpo["messages"],
                        model_parameters={"temperature": 0, "max_completion_tokens": self.max_tokens,
                                          "response_format": "json_object"}) as obs:
            return self._enviar(corpo, obs)

    def _enviar(self, corpo: Dict[str, Any], obs: Any) -> Optional[Dict[str, Any]]:
        try:
            resposta = httpx.post(f"{self.base_url}/chat/completions", json=corpo, timeout=self.timeout,
                                  headers={"Authorization": f"Bearer {self.api_key}"})
            resposta.raise_for_status()
            dados = resposta.json()
            escolha = dados["choices"][0]
            if obs is not None:
                uso = dados.get("usage") or {}
                obs.update(output=escolha.get("message", {}).get("content", ""), usage_details={
                    "input": int(uso.get("prompt_tokens") or 0), "output": int(uso.get("completion_tokens") or 0)})
            if escolha.get("finish_reason") != "stop":
                if obs is not None:
                    obs.update(level="WARNING", status_message=f"finish_reason={escolha.get('finish_reason')}")
                return None
            bruto = json.loads(escolha["message"]["content"])
            if isinstance(bruto, dict):
                return bruto
            if obs is not None:
                obs.update(level="WARNING", status_message="JSON fora do esquema esperado")
            return None
        except Exception as exc:
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
                marcar_limite_externo()
            if obs is not None:
                obs.update(level="ERROR", status_message=f"{type(exc).__name__}: {exc}")
            return None
