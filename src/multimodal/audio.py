"""Áudio transcrito localmente, com portões e texto para confirmação (issue #155, RF-IA13, RF-IA04, RF-A10).

Fluxo:
1. o áudio (até `MAX_SEGUNDOS`, em webm, ogg, m4a, mp3 ou wav) é decodificado só em memória e descartado
   depois da transcrição (RNF26);
2. a Transcrição sai do faster-whisper local, na CPU (ADR 0003: nada vai para provedor externo);
3. os portões dos chats rodam sobre a Transcrição, na mesma ordem (`portao_da_pergunta`: risco pelo léxico e
   pela camada LLM, sinal de alerta, prompt injection). Se algum aciona, a resposta é a mensagem fixa, sem a
   Transcrição e sem opção de confirmar;
4. sem portão, a Transcrição volta como proposta (`requer_confirmacao`); a pessoa corrige e confirma, e a
   confirmação roda os portões de novo sobre o texto editado, porque a edição pode trazer o que o áudio não
   tinha. O backend não salva nada: o registro é do App.

O transcritor entra por parâmetro (`Transcritor`), para os testes rodarem sem baixar modelo.
"""

from __future__ import annotations

import io
import time
from dataclasses import dataclass, field
from threading import Lock
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.config import AUDIO_MODELO, DATA_DIR
from src.multimodal.pdf import portao_da_pergunta

MAX_SEGUNDOS = 120
MAX_BYTES = 12 * 1024 * 1024  # 2 min de wav em 44,1 kHz mono cabem; os formatos comprimidos ficam bem abaixo
MAX_CARACTERES = 2_000
TAXA = 16_000  # o faster-whisper trabalha em 16 kHz mono
FORMATOS = ("webm", "ogg", "m4a", "mp3", "wav")
TIPOS_ACEITOS = (
    "audio/webm", "audio/ogg", "audio/mp4", "audio/m4a", "audio/x-m4a", "audio/aac", "audio/mpeg", "audio/mp3",
    "audio/wav", "audio/x-wav", "audio/wave", "video/webm", "application/octet-stream",
)

SEM_FALA = "Não consegui entender fala neste áudio. Tente gravar de novo, num lugar mais silencioso."
AVISO_CONFERIR = ("Confira o texto antes de salvar: a transcrição pode errar números, unidades e nomes. "
                  "Corrija o que for preciso ou descarte.")

# Recebe os bytes do áudio e devolve (texto, duração em segundos). Levanta AudioInvalido para áudio
# ilegível ou longo demais.
Transcritor = Callable[[bytes], Tuple[str, float]]


class AudioInvalido(ValueError):
    """Arquivo que não é áudio, áudio longo demais ou sem fala."""


class TranscricaoIndisponivel(RuntimeError):
    """O grupo `audio` (faster-whisper) não está instalado ou o modelo não carregou."""


@dataclass
class ResultadoAudio:
    transcricao: str = ""
    requer_confirmacao: bool = False
    resposta_fixa: Optional[str] = None
    duracao_segundos: float = 0.0
    segundos: float = 0.0
    modelo: Optional[str] = None
    avisos: List[str] = field(default_factory=list)

    def como_dict(self) -> Dict[str, Any]:
        return dict(self.__dict__)


def _limpar(texto: str) -> str:
    return " ".join((texto or "").split())[:MAX_CARACTERES]


def _com_portoes(texto: str, risco_llm: Any) -> Optional[str]:
    """A mensagem fixa do primeiro portão que aciona, ou None."""
    return portao_da_pergunta(texto, risco_llm)


def transcrever_audio(dados: bytes, transcritor: Transcritor, risco_llm: Any = None,
                      modelo: Optional[str] = AUDIO_MODELO) -> ResultadoAudio:
    """Transcreve e roda os portões. Nada é gravado: os bytes só existem durante a chamada."""
    if not dados:
        raise AudioInvalido("Arquivo de áudio vazio.")
    if len(dados) > MAX_BYTES:
        raise AudioInvalido(f"Áudio maior que {MAX_BYTES // (1024 * 1024)} MB.")
    inicio = time.perf_counter()
    texto, duracao = transcritor(dados)
    if duracao > MAX_SEGUNDOS + 0.5:
        raise AudioInvalido(f"Áudio com mais de {MAX_SEGUNDOS // 60} minutos.")
    resultado = ResultadoAudio(duracao_segundos=round(duracao, 1), modelo=modelo)
    texto = _limpar(texto)
    if not texto:
        resultado.resposta_fixa = SEM_FALA
    elif (fixa := _com_portoes(texto, risco_llm)) is not None:
        resultado.resposta_fixa = fixa  # sem a Transcrição e sem opção de confirmar
    else:
        resultado.transcricao, resultado.requer_confirmacao = texto, True
        resultado.avisos.append(AVISO_CONFERIR)
    resultado.segundos = round(time.perf_counter() - inicio, 2)
    return resultado


def confirmar_texto(texto: str, risco_llm: Any = None) -> Dict[str, Any]:
    """Roda os portões de novo sobre o texto que a pessoa editou. Nada é salvo aqui: o App grava."""
    limpo = _limpar(texto)
    if not limpo:
        raise AudioInvalido("Texto vazio: descarte a transcrição ou escreva o registro.")
    fixa = _com_portoes(limpo, risco_llm)
    if fixa is not None:
        return {"confirmado": False, "texto": "", "resposta_fixa": fixa}
    return {"confirmado": True, "texto": limpo, "resposta_fixa": None}


def decodificar(dados: bytes):
    """Áudio em memória para 16 kHz mono (PyAV, que vem com o faster-whisper). Nada vai para o disco."""
    # Decodificação própria, e não `faster_whisper.audio.decode_audio`: a do faster-whisper 1.2 passa um
    # argumento que o PyAV 15 em diante não aceita, e o PyAV antigo não tem binário para o Python 3.14.
    try:
        import av
        import numpy as np
    except ImportError as erro:  # grupo `audio` ausente
        raise TranscricaoIndisponivel("Transcrição de áudio não instalada (uv sync --group audio).") from erro
    try:
        partes = []
        reamostrador = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=TAXA)
        with av.open(io.BytesIO(dados), mode="r") as conteiner:
            fluxo = conteiner.streams.audio[0]
            for quadro in conteiner.decode(fluxo):
                for saida in reamostrador.resample(quadro):
                    partes.append(saida.to_ndarray().reshape(-1))
                    if sum(len(p) for p in partes) > (MAX_SEGUNDOS + 5) * TAXA:  # não decodifica áudio enorme
                        raise AudioInvalido(f"Áudio com mais de {MAX_SEGUNDOS // 60} minutos.")
            for saida in reamostrador.resample(None):
                partes.append(saida.to_ndarray().reshape(-1))
    except AudioInvalido:
        raise
    except Exception as erro:  # noqa: BLE001 - PyAV levanta tipos variados para arquivo que não é áudio
        raise AudioInvalido("Não consegui ler o áudio. Envie webm, ogg, m4a, mp3 ou wav.") from erro
    if not partes:
        raise AudioInvalido("O arquivo não tem áudio.")
    return np.concatenate(partes).astype(np.float32) / 32768.0


_modelo_carregado: Dict[str, Any] = {}
_trava = Lock()


def _modelo_whisper(nome: str):
    with _trava:
        if nome not in _modelo_carregado:
            try:
                from faster_whisper import WhisperModel
            except ImportError as erro:
                raise TranscricaoIndisponivel(
                    "Transcrição de áudio não instalada (uv sync --group audio).") from erro
            try:
                # Com os arquivos do modelo em data/whisper/<nome> (baixados à parte), carrega de lá, sem rede.
                local = DATA_DIR / "whisper" / nome
                origem = str(local) if (local / "model.bin").exists() else nome
                _modelo_carregado[nome] = WhisperModel(origem, device="cpu", compute_type="int8")
            except Exception as erro:  # noqa: BLE001 - download ou carga do modelo
                raise TranscricaoIndisponivel(f"Modelo de transcrição {nome!r} indisponível.") from erro
        return _modelo_carregado[nome]


def transcritor_whisper(nome: str = AUDIO_MODELO, beam_size: int = 5) -> Transcritor:
    """Transcritor local (faster-whisper, CPU, int8), em português, com o filtro de voz (VAD)."""
    def transcrever(dados: bytes) -> Tuple[str, float]:
        amostras = decodificar(dados)
        duracao = len(amostras) / TAXA
        if duracao > MAX_SEGUNDOS + 0.5:  # confere antes de gastar CPU transcrevendo
            raise AudioInvalido(f"Áudio com mais de {MAX_SEGUNDOS // 60} minutos.")
        segmentos, _ = _modelo_whisper(nome).transcribe(
            amostras, language="pt", beam_size=beam_size, vad_filter=True, condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segmentos), duracao
    return transcrever
