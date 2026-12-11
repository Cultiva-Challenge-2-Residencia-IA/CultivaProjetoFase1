"""Vigia da VPS: confere a API, o Ollama, o saldo do DeepSeek, o disco e a memória, e avisa pelo Telegram.

    python -m src.operacao.vigia --loop 300     # serviço `vigia` do infra/docker-compose.yml
    python -m src.operacao.vigia --uma-vez
    python -m src.operacao.vigia --teste        # manda uma mensagem de teste

Avisa só na mudança de situação (alerta novo e normalização) e só depois de `VIGIA_FALHAS` verificações seguidas
com problema (padrão 2): a subida de um deploy leva alguns minutos e não deve virar alerta. A cada ciclo, avisa o
Healthchecks.io (`HEALTHCHECKS_URL`): se a VPS inteira cair, é a ausência desse sinal que dispara o aviso, porque
o vigia não tem como avisar de dentro de uma máquina desligada.

Variáveis: VIGIA_API, VIGIA_ESTADO, VIGIA_FALHAS, VIGIA_DISCO, DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL,
DEEPSEEK_SALDO_MINIMO, HEALTHCHECKS_URL, TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID.
"""

import argparse
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx

from src.operacao.estado import EstadoDosAlertas
from src.operacao.telegram import enviar

DISCO_MAXIMO = 0.85
MEMORIA_MINIMA_MB = 300


def _env_float(nome: str, padrao: float) -> float:
    try:
        return float(os.getenv(nome, "") or padrao)
    except ValueError:
        return padrao


def memoria_disponivel_mb(caminho: str = "/proc/meminfo") -> Optional[float]:
    try:
        for linha in Path(caminho).read_text().splitlines():
            if linha.startswith("MemAvailable:"):
                return int(linha.split()[1]) / 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def verificar_api(http: httpx.Client, api: str) -> Dict[str, Optional[str]]:
    try:
        resposta = http.get(f"{api}/health", timeout=150)
    except httpx.HTTPError:
        return {"api": "A API não respondeu em /health", "ollama": None}
    if resposta.status_code != 200:
        return {"api": f"A API respondeu {resposta.status_code} em /health", "ollama": None}
    try:
        ollama = resposta.json().get("ollama_available")
    except ValueError:
        ollama = None
    return {"api": None,
            "ollama": ("O Ollama (computador com GPU) está fora do ar: quem escolheu a IA do Cultiva recebe 503"
                       if ollama is False else None)}


SALDO_CONSULTA_OK = "A consulta do saldo do DeepSeek voltou a funcionar"


def verificar_saldo(http: httpx.Client, chave: str, base: str, minimo: float) -> Tuple[Optional[str], Optional[str]]:
    """(problema, texto de normalidade), os dois com o saldo e o limite de aviso **de agora**. Sem chave, nenhum."""
    if not chave:
        return None, None
    try:
        resposta = http.get(f"{base.rstrip('/')}/user/balance", headers={"Authorization": f"Bearer {chave}"},
                            timeout=20)
        if resposta.status_code != 200:
            return f"Não consegui consultar o saldo do DeepSeek (HTTP {resposta.status_code})", SALDO_CONSULTA_OK
        dados = resposta.json()
    except (httpx.HTTPError, ValueError):
        return "Não consegui consultar o saldo do DeepSeek", SALDO_CONSULTA_OK
    if dados.get("is_available") is False:
        return "O saldo do DeepSeek acabou: a IA externa vai falhar", "O DeepSeek voltou a ter saldo"
    normal = "Saldo do DeepSeek disponível"
    for linha in dados.get("balance_infos", []):
        try:
            total = float(linha.get("total_balance"))
        except (TypeError, ValueError):
            continue
        moeda = linha.get("currency", "")
        if total < minimo:
            return (f"Saldo do DeepSeek abaixo do limite de aviso: {total:.2f} {moeda} (avisa abaixo de "
                    f"{minimo:.2f} {moeda}; o limite é a variável DEEPSEEK_SALDO_MINIMO)"), normal
        normal = f"Saldo do DeepSeek: {total:.2f} {moeda}, acima do limite de aviso de {minimo:.2f} {moeda}"
    return None, normal


def verificar_maquina(disco: str) -> Tuple[Dict[str, Optional[str]], Dict[str, str]]:
    """(problemas, textos de normalidade) do disco e da memória, com os valores de agora."""
    problemas: Dict[str, Optional[str]] = {"disco": None, "memoria": None}
    normais: Dict[str, str] = {}
    try:
        uso = shutil.disk_usage(disco)
        usado = uso.used / uso.total
        if usado > DISCO_MAXIMO:
            problemas["disco"] = (f"Disco da VPS com {usado:.0%} de uso ({uso.free / 1e9:.1f} GB livres; "
                                  f"avisa acima de {DISCO_MAXIMO:.0%})")
        normais["disco"] = f"Disco da VPS com {usado:.0%} de uso, abaixo do limite de aviso de {DISCO_MAXIMO:.0%}"
    except OSError:
        pass
    livre = memoria_disponivel_mb()
    if livre is not None:
        if livre < MEMORIA_MINIMA_MB:
            problemas["memoria"] = (f"Pouca memória livre na VPS: {livre:.0f} MB disponíveis "
                                    f"(avisa abaixo de {MEMORIA_MINIMA_MB} MB)")
        normais["memoria"] = (f"Memória livre da VPS em {livre:.0f} MB, acima do limite de aviso de "
                              f"{MEMORIA_MINIMA_MB} MB")
    return problemas, normais


def verificar(http: httpx.Client) -> Tuple[Dict[str, Optional[str]], Dict[str, str]]:
    """(problemas por chave, textos de normalidade por chave); o limite do saldo é lido do ambiente a cada ciclo."""
    resultado = verificar_api(http, os.getenv("VIGIA_API", "http://127.0.0.1:8000").rstrip("/"))
    normais: Dict[str, str] = {"api": "A API voltou a responder em /health", "ollama": "O Ollama voltou a responder"}
    problema, normal = verificar_saldo(
        http, os.getenv("DEEPSEEK_API_KEY", "").strip(),
        os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"), _env_float("DEEPSEEK_SALDO_MINIMO", 2.0))
    resultado["saldo_deepseek"] = problema
    if normal:
        normais["saldo_deepseek"] = normal
    disco = os.getenv("VIGIA_DISCO") or ("/app/data/vector_store" if Path("/app/data/vector_store").exists() else "/")
    problemas_maquina, normais_maquina = verificar_maquina(disco)
    resultado.update(problemas_maquina)
    normais.update(normais_maquina)
    return resultado, normais


def ciclo(http: httpx.Client, caminho_estado: Optional[Path], falhas: int) -> List[str]:
    estado = EstadoDosAlertas.carregar(caminho_estado)
    resultados, normais = verificar(http)
    novos, resolvidos = estado.atualizar(resultados, falhas_para_alertar=falhas, normais=normais)
    estado.salvar(caminho_estado)
    mensagens = novos + resolvidos
    for mensagem in mensagens:
        enviar(f"CULTIVA VPS\n{mensagem}", http=http)
    url = os.getenv("HEALTHCHECKS_URL", "").strip()
    if url:
        try:
            http.get(url, timeout=15)
        except httpx.HTTPError:
            print("Healthchecks: não consegui avisar")
    return mensagens


def main(argv: Optional[List[str]] = None) -> int:
    analise = argparse.ArgumentParser(description=__doc__)
    grupo = analise.add_mutually_exclusive_group()
    grupo.add_argument("--loop", type=int, metavar="SEGUNDOS", help="repete a cada N segundos")
    grupo.add_argument("--uma-vez", action="store_true")
    grupo.add_argument("--teste", action="store_true", help="manda uma mensagem de teste pelo Telegram")
    args = analise.parse_args(argv)

    if args.teste:
        ok = enviar("CULTIVA VPS\nTeste do vigia: se você leu isto, o Telegram está configurado.")
        print("Mensagem enviada." if ok else "Não enviou: confira TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID.")
        return 0 if ok else 1

    estado = Path(os.getenv("VIGIA_ESTADO", "/app/estado/vigia.json"))
    falhas = int(_env_float("VIGIA_FALHAS", 2))
    with httpx.Client() as http:
        while True:
            for mensagem in ciclo(http, estado, falhas):
                print(mensagem, flush=True)
            if not args.loop:
                return 0
            time.sleep(args.loop)


if __name__ == "__main__":
    sys.exit(main())
