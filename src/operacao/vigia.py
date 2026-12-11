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
from typing import Dict, List, Optional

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


def verificar_saldo(http: httpx.Client, chave: str, base: str, minimo: float) -> Optional[str]:
    if not chave:
        return None
    try:
        resposta = http.get(f"{base.rstrip('/')}/user/balance", headers={"Authorization": f"Bearer {chave}"},
                            timeout=20)
        if resposta.status_code != 200:
            return f"Não consegui consultar o saldo do DeepSeek (HTTP {resposta.status_code})"
        dados = resposta.json()
    except (httpx.HTTPError, ValueError):
        return "Não consegui consultar o saldo do DeepSeek"
    if dados.get("is_available") is False:
        return "O saldo do DeepSeek acabou: a IA externa vai falhar"
    for linha in dados.get("balance_infos", []):
        try:
            total = float(linha.get("total_balance"))
        except (TypeError, ValueError):
            continue
        if total < minimo:
            return f"Saldo baixo no DeepSeek: {total:.2f} {linha.get('currency', '')} (mínimo {minimo:.2f})"
    return None


def verificar_maquina(disco: str) -> Dict[str, Optional[str]]:
    resultado: Dict[str, Optional[str]] = {"disco": None, "memoria": None}
    try:
        uso = shutil.disk_usage(disco)
        if uso.used / uso.total > DISCO_MAXIMO:
            resultado["disco"] = (f"Disco da VPS com {uso.used / uso.total:.0%} de uso "
                                  f"({uso.free / 1e9:.1f} GB livres)")
    except OSError:
        pass
    livre = memoria_disponivel_mb()
    if livre is not None and livre < MEMORIA_MINIMA_MB:
        resultado["memoria"] = f"Pouca memória livre na VPS: {livre:.0f} MB disponíveis"
    return resultado


def verificar(http: httpx.Client) -> Dict[str, Optional[str]]:
    resultado = verificar_api(http, os.getenv("VIGIA_API", "http://127.0.0.1:8000").rstrip("/"))
    resultado["saldo_deepseek"] = verificar_saldo(
        http, os.getenv("DEEPSEEK_API_KEY", "").strip(),
        os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"), _env_float("DEEPSEEK_SALDO_MINIMO", 2.0))
    disco = os.getenv("VIGIA_DISCO") or ("/app/data/vector_store" if Path("/app/data/vector_store").exists() else "/")
    resultado.update(verificar_maquina(disco))
    return resultado


def ciclo(http: httpx.Client, caminho_estado: Optional[Path], falhas: int) -> List[str]:
    estado = EstadoDosAlertas.carregar(caminho_estado)
    novos, resolvidos = estado.atualizar(verificar(http), falhas_para_alertar=falhas)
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
