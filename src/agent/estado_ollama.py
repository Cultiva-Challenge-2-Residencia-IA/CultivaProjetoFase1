"""Estado do Ollama por mensagem do chat (issue #207).

Cada mensagem do chat confere uma vez se o Ollama está no ar, na primeira etapa que precisa dele (risco,
reescrita, síntese...). O resultado vale até o fim da mensagem:

- **Fora do ar:** nenhuma etapa tenta o Ollama de novo. Com o consentimento do pedido e o Groq liberado, todas
  as etapas seguem pelo Groq; sem eles, o chat responde 503 quando precisa do LLM.
- **No ar, mas uma chamada falha no meio** (conexão caída, leitura interrompida, tempo esgotado): a mensagem
  passa a valer como "Ollama fora" e o resto dela segue pelo Groq, sem esperar a conexão estourar de novo.
- **Mensagem seguinte:** confere de novo. Não há pausa entre mensagens: o Ollama volta a ser usado assim que
  responde.

O estado é por mensagem (`ContextVar`) e só existe no chat do produto (`ServicoDeChat(exigir_llm=True)`).
Avaliação, importação de documentos e `/consult` não têm estado e seguem como antes.
"""

import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator, Optional

import httpx

from src.observabilidade import observacao

SONDA_TIMEOUT_S = 2.0
VALIDADE_DO_STATUS_S = 5.0


def ollama_no_ar(base_url: str, timeout: float = SONDA_TIMEOUT_S) -> bool:
    """O Ollama responde a `/api/tags`."""
    try:
        with httpx.Client(timeout=timeout) as cliente:
            return cliente.get(f"{base_url.rstrip('/')}/api/tags").status_code == 200
    except Exception:
        return False


class _Estado:
    def __init__(self) -> None:
        self.fora: Optional[bool] = None  # None: ainda não conferido nesta mensagem
        self.trava = threading.Lock()


_ESTADO: ContextVar[Optional[_Estado]] = ContextVar("estado_do_ollama_na_mensagem", default=None)


@contextmanager
def estado_por_mensagem(ativo: bool = True) -> Iterator[None]:
    """Abre o estado de uma mensagem. Sem `ativo`, nada muda (avaliação e testes)."""
    marca = _ESTADO.set(_Estado() if ativo else None)
    try:
        yield
    finally:
        _ESTADO.reset(marca)


def tem_estado() -> bool:
    return _ESTADO.get() is not None


def ollama_fora(base_url: str) -> bool:
    """Confere o Ollama na primeira chamada da mensagem e guarda o resultado. Sem estado, devolve False."""
    estado = _ESTADO.get()
    if estado is None:
        return False
    with estado.trava:
        if estado.fora is None:
            inicio = time.perf_counter()
            with observacao("ollama_status", tipo="span") as obs:
                estado.fora = not ollama_no_ar(base_url)
                obs.update(metadata={"ollama_no_ar": not estado.fora,
                                     "segundos": round(time.perf_counter() - inicio, 3)})
        return estado.fora


def marcar_fora() -> None:
    """Uma chamada ao Ollama falhou no meio da mensagem: o resto dela não tenta o Ollama de novo."""
    estado = _ESTADO.get()
    if estado is not None:
        with estado.trava:
            estado.fora = True


_cache = {"ate": 0.0, "no_ar": False}
_trava_cache = threading.Lock()


def ollama_no_ar_em_cache(base_url: str) -> bool:
    """Para o `GET /chat/status`: o App consulta de tempos em tempos, e a conferência vale por alguns segundos."""
    with _trava_cache:
        agora = time.monotonic()
        if agora >= _cache["ate"]:
            _cache["no_ar"] = ollama_no_ar(base_url)
            _cache["ate"] = agora + VALIDADE_DO_STATUS_S
        return bool(_cache["no_ar"])


def limpar_cache_do_status() -> None:
    with _trava_cache:
        _cache["ate"] = 0.0
