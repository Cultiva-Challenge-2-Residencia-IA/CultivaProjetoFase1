"""Chamada ao LLM local que devolve JSON livre (issue #99): reescrita de consulta e Sincronizador.

Usa o Ollama local do ADR 0004, com `think` desligado e saída em JSON. Qualquer falha (Ollama fora,
tempo esgotado, JSON inválido) devolve None, e quem chamou segue o caminho sem LLM. O texto já chega
mascarado de quem chama (RNF05).
"""

import json
from typing import Any, Dict, Optional

import httpx

from src.agent.groq_json import ClienteJsonGroq, reserva_do_groq_pronta
from src.agent.estado_ollama import marcar_fora, ollama_fora
from src.agent.ollama_stream import chamar_ollama
from src.config import OLLAMA_BASE_URL, OLLAMA_MODEL, OLLAMA_NUM_CTX, OLLAMA_THINK, amostragem_llm
from src.observabilidade import observacao



class ClienteJsonOllama:
    def __init__(self, nome: str, base_url: str = OLLAMA_BASE_URL, modelo: str = OLLAMA_MODEL,
                 inatividade: Optional[float] = None, num_predict: int = 1024) -> None:
        self.nome, self.base_url, self.modelo = nome, base_url.rstrip("/"), modelo
        # Sem teto de tempo total: só o limite de inatividade do streaming (issue #128).
        self.inatividade, self.num_predict = inatividade, num_predict
        # Tipo do erro da última chamada que devolveu None (diagnóstico do Sincronizador, issue #107).
        self.ultimo_erro: Optional[str] = None

    def disponivel(self) -> bool:
        try:
            with httpx.Client(timeout=2.0) as cliente:
                return cliente.get(f"{self.base_url}/api/tags").status_code == 200
        except Exception:
            return False

    def __call__(self, sistema: str, usuario: str) -> Optional[Dict[str, Any]]:
        resultado = self._chamar_ollama(sistema, usuario)
        if resultado is None and reserva_do_groq_pronta():
            # Reserva do chat (ADR 0003, adendo de 2026-12-06): o Usuário consentiu o envio ao Groq neste pedido.
            # A generation `<nome>_groq` entra no trace (issue #207).
            return ClienteJsonGroq(max_tokens=max(self.num_predict, 1024), nome=self.nome)(sistema, usuario)
        return resultado

    def _chamar_ollama(self, sistema: str, usuario: str) -> Optional[Dict[str, Any]]:
        if ollama_fora(self.base_url):
            self.ultimo_erro = "ollama_fora"  # fora nesta mensagem: nem tenta (issue #207)
            return None
        payload = {
            "model": self.modelo,
            "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
            "format": "json", "stream": False, "think": OLLAMA_THINK,
            "options": {**amostragem_llm(), "num_ctx": OLLAMA_NUM_CTX, "num_predict": self.num_predict},
        }
        self.ultimo_erro = None
        with observacao(self.nome, tipo="generation", model=self.modelo, input=payload["messages"]) as obs:
            try:
                dados = chamar_ollama(self.base_url, payload, self.inatividade)
                conteudo = dados.get("message", {}).get("content", "")
                obs.update(output=conteudo, usage_details={
                    "input": int(dados.get("prompt_eval_count") or 0), "output": int(dados.get("eval_count") or 0)})
                if dados.get("done_reason") == "length":
                    self.ultimo_erro = "limite_de_tokens"
                bruto = json.loads(conteudo)
                return bruto if isinstance(bruto, dict) else None
            except Exception as exc:
                if isinstance(exc, httpx.TransportError):
                    marcar_fora()  # o resto desta mensagem não tenta o Ollama de novo
                self.ultimo_erro = self.ultimo_erro or type(exc).__name__
                if reserva_do_groq_pronta():
                    # O Groq assume em seguida: a falha do Ollama é esperada, e não um erro do pedido (issue #207).
                    obs.update(level="WARNING", status_message="Ollama indisponível, segue para o Groq")
                else:
                    obs.update(level="ERROR", status_message=f"{type(exc).__name__}: {exc}")
                return None
