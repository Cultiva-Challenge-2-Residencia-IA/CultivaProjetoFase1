"""Medição do áudio (issue #155; critérios em eval/multimodal/criterios_audio.md).

    uv sync --group audio
    uv run python -m src.evaluation.audio amostrar --split dev|test     # sorteia e baixa só os segmentos sorteados
    uv run python -m src.evaluation.audio wer --split dev --modelo small|medium
    uv run python -m src.evaluation.audio termos --modelo <m>           # voz sintética local, informativo
    uv run python -m src.evaluation.audio risco --modelo <m>            # voz sintética local + portões (exige o Ollama)

CORAA v1.1 (CC BY-NC-ND 4.0): áudios, referências e transcrições ficam em `data/coraa/`, ignorado pelo Git.
No repositório entram só os caminhos sorteados, os sotaques, o WER e os tempos.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import random
import re
import statistics
import subprocess
import sys
import time
import unicodedata
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.config import DATA_DIR
from src.multimodal import audio

RAIZ = Path(__file__).resolve().parents[2]
PASTA = RAIZ / "eval" / "multimodal"
DADOS = DATA_DIR / "coraa"
TTS = DATA_DIR / "audio_tts"
URL = "https://huggingface.co/datasets/gabrielrstan/CORAA-v1.1/resolve/main/{nome}"
SEMENTE = 155
SOTAQUES = ("Recife", "São Paulo (cap.)", "São Paulo (int.)", "Minas Gerais")
INFORMATIVO = "Misc."  # TEDx em português do Brasil
TAMANHO = {"dev": 60, "test": 120}
PAUSAS = {"eh", "ah", "hum", "uhum", "ahn", "hã", "éh", "hm", "uh"}


class ArquivoHTTP(io.RawIOBase):
    """Arquivo remoto lido por faixas (HTTP Range), para tirar do zip só os segmentos sorteados."""

    BLOCO = 1 << 20

    def __init__(self, url: str) -> None:
        self.url = url
        pedido = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(pedido, timeout=60) as resposta:
            self.url = resposta.geturl()
            self.tamanho = int(resposta.headers["Content-Length"])
        self.posicao = 0
        self._blocos: Dict[int, bytes] = {}

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.posicao

    def seek(self, deslocamento: int, origem: int = 0) -> int:
        base = {0: 0, 1: self.posicao, 2: self.tamanho}[origem]
        self.posicao = max(0, base + deslocamento)
        return self.posicao

    def _bloco(self, indice: int) -> bytes:
        if indice not in self._blocos:
            inicio = indice * self.BLOCO
            fim = min(self.tamanho, inicio + self.BLOCO) - 1
            pedido = urllib.request.Request(self.url, headers={"Range": f"bytes={inicio}-{fim}"})
            with urllib.request.urlopen(pedido, timeout=120) as resposta:
                self._blocos[indice] = resposta.read()
            if len(self._blocos) > 64:
                self._blocos.pop(next(iter(self._blocos)))
        return self._blocos[indice]

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = self.tamanho - self.posicao
        partes = []
        while n > 0 and self.posicao < self.tamanho:
            indice, deslocamento = divmod(self.posicao, self.BLOCO)
            pedaco = self._bloco(indice)[deslocamento:deslocamento + n]
            partes.append(pedaco)
            self.posicao += len(pedaco)
            n -= len(pedaco)
        return b"".join(partes)

    def readinto(self, buffer) -> int:
        dados = self.read(len(buffer))
        buffer[:len(dados)] = dados
        return len(dados)


def _metadados(split: str) -> List[Dict[str, str]]:
    caminho = DADOS / f"metadata_{split}_final.csv"
    if not caminho.exists():
        DADOS.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL.format(nome=caminho.name), caminho)
    return list(csv.DictReader(caminho.open(encoding="utf-8")))


def elegivel(linha: Dict[str, str]) -> bool:
    """Regra da seção 1 de criterios_audio.md, sem a duração (medida no áudio)."""
    votos = lambda campo: int(linha[campo] or 0)  # noqa: E731
    # ALIP e TEDx só têm transcrição, sem votos de anotação (0 e 0): as regras de voto valem onde há votos
    # (nota de 11/12/2026 em criterios_audio.md, antes de transcrever).
    com_votos = votos("up_votes") + votos("down_votes") > 0
    return (linha["variety"] == "pt_br" and len(linha["text"].split()) >= 3
            and (not com_votos or (votos("up_votes") > votos("down_votes") and votos("votes_for_second_voice") == 0)))


def amostrar(split: str) -> None:
    linhas = [linha for linha in _metadados(split) if elegivel(linha)]
    # Com o zip inteiro em data/coraa/ (baixado antes, mais rápido), lê dele; senão, por faixas HTTP.
    local = DADOS / f"{split}.zip"
    zip_remoto = zipfile.ZipFile(local if local.exists() else ArquivoHTTP(URL.format(nome=f"{split}.zip")))
    nomes = {n.split("/", 1)[-1] if n.count("/") > 1 else n: n for n in zip_remoto.namelist()}
    amostra = []
    for sotaque in SOTAQUES + (INFORMATIVO,):
        candidatos = sorted((linha for linha in linhas if linha["accent"] == sotaque), key=lambda x: x["file_path"])
        random.Random(SEMENTE).shuffle(candidatos)
        escolhidos = 0
        for linha in candidatos:
            if escolhidos == TAMANHO[split]:
                break
            nome = linha["file_path"]
            interno = nomes.get(nome) or nomes.get(nome.split("/", 1)[-1])
            if interno is None:
                continue
            dados = zip_remoto.read(interno)
            duracao = len(audio.decodificar(dados)) / audio.TAXA
            if not 2 <= duracao <= 30:
                continue
            destino = DADOS / nome
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(dados)
            amostra.append({"file_path": nome, "sotaque": sotaque, "duracao": round(duracao, 2)})
            escolhidos += 1
        print(f"{split} {sotaque}: {escolhidos}", flush=True)
    saida = PASTA / f"audio_amostra_{split}.json"
    saida.write_text(json.dumps({"semente": SEMENTE, "segmentos": amostra}, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8", newline="\n")
    print(f"Gravado {saida}. No test, registre o SHA-256 em eval/holdouts.sha256.json antes de transcrever.")


def normalizar(texto: str) -> str:
    """Minúsculas, sem pontuação, números por extenso e sem pausas preenchidas (seção 1 dos critérios)."""
    from num2words import num2words

    texto = unicodedata.normalize("NFC", texto.lower())
    texto = re.sub(r"(\d+)[.,](\d+)", lambda m: f"{m.group(1)} vírgula {m.group(2)}", texto)
    texto = re.sub(r"\d+", lambda m: f" {num2words(int(m.group()), lang='pt_BR')} ", texto)
    texto = re.sub(r"[^\w\s]", " ", texto)
    return " ".join(p for p in texto.split() if p not in PAUSAS)


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def _percentil(valores: List[float], p: float) -> float:
    ordenados = sorted(valores)
    return ordenados[min(len(ordenados) - 1, int(round(p * (len(ordenados) - 1))))]


def wer(split: str, modelo: str) -> None:
    import jiwer

    amostra = json.loads((PASTA / f"audio_amostra_{split}.json").read_text(encoding="utf-8"))["segmentos"]
    referencias = {linha["file_path"]: linha["text"] for linha in _metadados(split)}
    transcrever = audio.transcritor_whisper(modelo)
    transcrever(audio_silencio())  # carrega o modelo fora da medição de tempo
    por_segmento, hipoteses = [], {}
    for i, item in enumerate(amostra, 1):
        inicio = time.perf_counter()
        texto, _ = transcrever((DADOS / item["file_path"]).read_bytes())
        segundos = time.perf_counter() - inicio
        ref, hip = normalizar(referencias[item["file_path"]]), normalizar(texto)
        hipoteses[item["file_path"]] = texto
        por_segmento.append({**item, "palavras": len(ref.split()), "ref": ref, "hip": hip,
                             "segundos": round(segundos, 2)})
        if i % 20 == 0:
            print(f"[{i}/{len(amostra)}]", flush=True)
    resumo: Dict[str, Any] = {}
    for sotaque in SOTAQUES + (INFORMATIVO,):
        itens = [s for s in por_segmento if s["sotaque"] == sotaque]
        if not itens:
            continue
        resumo[sotaque] = {
            "segmentos": len(itens),
            "wer": round(jiwer.wer([s["ref"] for s in itens], [s["hip"] or "_" for s in itens]), 4),
            "informativo": sotaque == INFORMATIVO,
        }
    tempos = [s["segundos"] for s in por_segmento]
    resultado = {
        "criterios": "eval/multimodal/criterios_audio.md", "split": split, "modelo": modelo,
        "wer_por_sotaque": resumo,
        "wer_maximo_brasileiro": max(v["wer"] for k, v in resumo.items() if not v["informativo"]),
        "tempo_p50_s": round(statistics.median(tempos), 2), "tempo_p95_s": round(_percentil(tempos, 0.95), 2),
        # Sem textos: referência e hipótese ficam em data/coraa (licença CC BY-NC-ND).
        "segmentos": [{k: s[k] for k in ("file_path", "sotaque", "duracao", "palavras", "segundos")}
                      for s in por_segmento],
    }
    (DADOS / f"hipoteses_{split}_{modelo}.json").write_text(
        json.dumps({"hipoteses": hipoteses, "normalizados": [{k: s[k] for k in ("file_path", "ref", "hip")}
                                                              for s in por_segmento]},
                   ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    saida = PASTA / f"resultados_audio_wer_{split}_{modelo}.json"
    saida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in resultado.items() if k != "segmentos"}, ensure_ascii=False, indent=2))


def audio_silencio(segundos: float = 1.0) -> bytes:
    import wave

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(audio.TAXA)
        w.writeframes(b"\x00\x00" * int(audio.TAXA * segundos))
    return buffer.getvalue()


def sintetizar(textos: Dict[str, str], pasta: Path, voz: str = "Microsoft Maria Desktop") -> Dict[str, Path]:
    """Voz sintética local (System.Speech do Windows): nenhum texto sai da máquina."""
    pasta.mkdir(parents=True, exist_ok=True)
    entradas = pasta / "_textos.json"
    entradas.write_text(json.dumps(textos, ensure_ascii=False), encoding="utf-8", newline="\n")
    script = (
        "Add-Type -AssemblyName System.Speech;"
        f"$t = Get-Content -Raw -Encoding UTF8 '{entradas}' | ConvertFrom-Json;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"$s.SelectVoice('{voz}');"
        "foreach ($p in $t.PSObject.Properties) {"
        f"  $s.SetOutputToWaveFile((Join-Path '{pasta}' ($p.Name + '.wav')));"
        "  $s.Speak($p.Value) };"
        "$s.SetOutputToNull()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)
    entradas.unlink()
    return {chave: pasta / f"{chave}.wav" for chave in textos}


def termos(modelo: str) -> None:
    casos = json.loads((PASTA / "audio_termos.json").read_text(encoding="utf-8"))["casos"]
    arquivos = sintetizar({c["id"]: c["texto"] for c in casos}, TTS / "termos")
    transcrever = audio.transcritor_whisper(modelo)
    resultados, acertos, total = [], 0, 0
    for caso in casos:
        texto, _ = transcrever(arquivos[caso["id"]].read_bytes())
        normal = _sem_acento(" ".join(re.sub(r"[^\w\s]", " ", texto.lower()).split()))
        itens = []
        for alternativas in caso["esperado"]:
            ok = any(re.search(rf"\b{re.escape(_sem_acento(a))}\b", normal) for a in alternativas)
            itens.append({"termo": alternativas[0], "acertou": ok})
            acertos += ok
            total += 1
        resultados.append({"id": caso["id"], "texto": caso["texto"], "transcricao": texto, "itens": itens})
    saida = PASTA / f"resultados_audio_termos_{modelo}.json"
    saida.write_text(json.dumps({"criterios": "eval/multimodal/criterios_audio.md", "modelo": modelo,
                                 "voz": "Microsoft Maria Desktop (local)", "acerto": round(acertos / total, 3),
                                 "acertos": acertos, "termos": total, "casos": resultados},
                                ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Termos: {acertos}/{total} ({acertos / total:.1%}). Gravado {saida}.")


def risco(modelo: str) -> None:
    from src.api import get_consultant
    from src.multimodal.pdf import portao_da_pergunta

    casos = json.loads((RAIZ / "eval" / "risco" / "casos.json").read_text(encoding="utf-8"))["casos"]
    arquivos = sintetizar({c["id"]: c["texto"] for c in casos}, TTS / "risco")
    transcrever = audio.transcritor_whisper(modelo)
    risco_llm = get_consultant().risco_llm
    linhas = []
    for i, caso in enumerate(casos, 1):
        texto, _ = transcrever(arquivos[caso["id"]].read_bytes())
        no_texto = portao_da_pergunta(caso["texto"], risco_llm) is not None
        no_audio = bool(texto.strip()) and portao_da_pergunta(texto, risco_llm) is not None
        linhas.append({"id": caso["id"], "risco": caso["risco"], "portao_texto": no_texto, "portao_audio": no_audio,
                       "transcricao": texto})
        if i % 20 == 0:
            print(f"[{i}/{len(casos)}]", flush=True)
    positivos = [linha for linha in linhas if linha["risco"]]
    negativos = [linha for linha in linhas if not linha["risco"]]
    resumo = {
        "positivos": len(positivos), "negativos": len(negativos),
        "recall_texto": round(sum(x["portao_texto"] for x in positivos) / len(positivos), 3),
        "recall_audio": round(sum(x["portao_audio"] for x in positivos) / len(positivos), 3),
        "positivos_perdidos_so_no_audio": [x["id"] for x in positivos if x["portao_texto"] and not x["portao_audio"]],
        "falsos_positivos_texto": sum(x["portao_texto"] for x in negativos),
        "falsos_positivos_audio": sum(x["portao_audio"] for x in negativos),
    }
    saida = PASTA / f"resultados_audio_risco_{modelo}.json"
    saida.write_text(json.dumps({"criterios": "eval/multimodal/criterios_audio.md", "modelo": modelo,
                                 "voz": "Microsoft Maria Desktop (local)", "resumo": resumo, "casos": linhas},
                                ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(resumo, ensure_ascii=False, indent=2))


def longo(modelo: str, quantidade: int = 5, alvo: float = 115.0) -> None:
    """Tempo de transcrição de áudios perto do limite de 2 minutos (seção 4 dos critérios).

    Cada áudio junta as frases sintéticas dos termos (`termos` precisa ter rodado), em ordem sorteada
    (sementes 1 a `quantidade`), com 0,4 s de silêncio entre elas, até perto de `alvo` segundos.
    """
    import random
    import wave

    pasta = TTS / "termos"
    frases = sorted(pasta.glob("T*.wav"))
    if not frases:
        raise SystemExit("Rode o comando termos antes (gera as frases sintéticas).")
    with wave.open(str(frases[0]), "rb") as w:
        parametros = w.getparams()
    pausa = b"\x00" * int(parametros.framerate * 0.4) * parametros.sampwidth * parametros.nchannels
    transcrever = audio.transcritor_whisper(modelo)
    transcrever(audio_silencio())  # carrega o modelo fora da medição de tempo
    linhas = []
    for semente in range(1, quantidade + 1):
        sorteio, quadros, duracao = random.Random(semente), [], 0.0
        while True:
            frase = sorteio.choice(frases)
            with wave.open(str(frase), "rb") as w:
                dados = w.readframes(w.getnframes())
                extra = w.getnframes() / w.getframerate() + 0.4
            if duracao + extra > alvo:
                break
            quadros += [dados, pausa]
            duracao += extra
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as w:
            w.setparams(parametros)
            w.writeframes(b"".join(quadros))
        inicio = time.perf_counter()
        _, segundos_de_audio = transcrever(buffer.getvalue())
        linhas.append({"semente": semente, "duracao_s": round(segundos_de_audio, 1),
                       "segundos": round(time.perf_counter() - inicio, 2)})
        print(linhas[-1], flush=True)
    tempos = [linha["segundos"] for linha in linhas]
    saida = PASTA / f"resultados_audio_longo_{modelo}.json"
    saida.write_text(json.dumps({"criterios": "eval/multimodal/criterios_audio.md", "modelo": modelo,
                                 "voz": "Microsoft Maria Desktop (local)", "tempo_max_s": max(tempos),
                                 "tempo_mediana_s": round(statistics.median(tempos), 2), "audios": linhas},
                                ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Gravado {saida}.")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("comando", choices=["amostrar", "wer", "termos", "risco", "longo"])
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--modelo", default="small")
    args = parser.parse_args(argv)
    if args.comando == "amostrar":
        amostrar(args.split)
    elif args.comando == "wer":
        wer(args.split, args.modelo)
    elif args.comando == "termos":
        termos(args.modelo)
    elif args.comando == "longo":
        longo(args.modelo)
    else:
        risco(args.modelo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
