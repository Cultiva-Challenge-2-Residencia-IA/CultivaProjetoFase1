"""Alertas por limite sobre as métricas de produção do Langfuse (workflow agendado de hora em hora).

    python -m src.operacao.limites [--estado .estado/limites.json] [--horas 24]

Lê as métricas dos chats na janela, compara com `eval/operacao.toml` e manda pelo Telegram só o que mudou de
situação: alerta novo e normalização. O estado (o que já foi avisado) fica num arquivo que o workflow guarda no cache.
"""

import argparse
import os
import sys
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.operacao.estado import EstadoDosAlertas
from src.operacao.langfuse_metricas import ClienteLangfuse, ErroLangfuse, Janela, coletar
from src.operacao.telegram import enviar

CAMINHO_PADRAO = Path("eval/operacao.toml")
CHAVE_LANGFUSE = "langfuse_inacessivel"


def carregar_config(caminho: Path = CAMINHO_PADRAO) -> Dict[str, Any]:
    with open(caminho, "rb") as arquivo:
        return tomllib.load(arquivo)


def avaliar(janela: Janela, limites: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """Chave -> descrição do problema, ou None se está bem (ou se a amostra é pequena demais para julgar)."""
    minima = int(limites["amostra_minima"])
    horas = int(limites["janela_horas"])
    resultado: Dict[str, Optional[str]] = {}

    p95 = janela.p95_chat_s
    resultado["p95_chat"] = (
        f"p95 do chat em {p95:.0f} s nas últimas {horas} h (limite {limites['p95_chat_segundos']} s)"
        if janela.chats >= minima and p95 is not None and p95 > limites["p95_chat_segundos"] else None)

    sintese = janela.media("sintese_extrativa")
    resultado["sintese_extrativa"] = (
        f"{sintese:.0%} das respostas caíram na síntese extrativa nas últimas {horas} h "
        f"(limite {limites['taxa_sintese_extrativa']:.0%}): o LLM está falhando ou estourando o tempo"
        if janela.chats >= minima and sintese is not None and sintese > limites["taxa_sintese_extrativa"] else None)

    taxa_erros = janela.erros_llm / janela.total_geracoes if janela.total_geracoes else 0.0
    resultado["erros_llm"] = (
        f"{taxa_erros:.0%} das chamadas ao LLM deram erro nas últimas {horas} h "
        f"({janela.erros_llm} de {janela.total_geracoes}; limite {limites['taxa_erros_llm']:.0%})"
        if janela.total_geracoes >= minima and taxa_erros > limites["taxa_erros_llm"] else None)

    tokens = janela.tokens_externos()
    resultado["tokens_deepseek"] = (
        f"{tokens:,} tokens do DeepSeek nas últimas {horas} h (limite {int(limites['tokens_deepseek_por_janela']):,})"
        .replace(",", ".") if tokens > limites["tokens_deepseek_por_janela"] else None)

    incorretas = 0
    if "resposta_incorreta" in janela.medias:
        media, n = janela.medias["resposta_incorreta"]
        incorretas = round(media * n)
    resultado["resposta_incorreta"] = (
        f"{incorretas} resposta(s) marcada(s) como incorreta(s) nas últimas {horas} h (RF-IA15)"
        if incorretas > limites["respostas_incorretas_maximo"] else None)
    return resultado


def resumo(janela: Janela, resultado: Dict[str, Optional[str]]) -> str:
    def pct(valor: Optional[float]) -> str:
        return "sem dados" if valor is None else f"{valor:.1%}"

    linhas: List[str] = [
        f"### Métricas de produção, {janela.inicio:%d/%m %H:%M} a {janela.fim:%d/%m %H:%M} (UTC)", "",
        "| Medida | Valor |", "|---|---:|",
        f"| Chats | {janela.chats} |",
        f"| p95 do chat | {'sem dados' if janela.p95_chat_s is None else f'{janela.p95_chat_s:.1f} s'} |",
        f"| Síntese extrativa | {pct(janela.media('sintese_extrativa'))} |",
        f"| \"Não sei\" | {pct(janela.media('nao_sei'))} |",
        f"| Chamadas ao LLM (erros) | {janela.total_geracoes} ({janela.erros_llm}) |",
        f"| Tokens do DeepSeek | {janela.tokens_externos()} |", "",
    ]
    abertos = [p for p in resultado.values() if p]
    linhas.append("Alertas: " + ("nenhum." if not abertos else ""))
    linhas.extend(f"- {p}" for p in abertos)
    return "\n".join(linhas) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    analise = argparse.ArgumentParser(description=__doc__)
    analise.add_argument("--config", type=Path, default=CAMINHO_PADRAO)
    analise.add_argument("--estado", type=Path, default=None)
    analise.add_argument("--horas", type=int, default=None)
    args = analise.parse_args(argv)

    config = carregar_config(args.config)["limites"]
    agora = datetime.now(timezone.utc)
    horas = args.horas or int(config["janela_horas"])
    estado = EstadoDosAlertas.carregar(args.estado)

    try:
        janela = coletar(ClienteLangfuse.do_ambiente(), agora - timedelta(hours=horas), agora)
    except ErroLangfuse as erro:
        novos, _ = estado.atualizar({CHAVE_LANGFUSE: f"não consegui ler as métricas do Langfuse: {erro}"},
                                    falhas_para_alertar=3)
        estado.salvar(args.estado)
        for mensagem in novos:
            enviar(mensagem)
        print(f"Erro ao ler o Langfuse: {erro}", file=sys.stderr)
        return 1

    resultado = avaliar(janela, {**config, "janela_horas": horas})
    resultado[CHAVE_LANGFUSE] = None
    novos, resolvidos = estado.atualizar(resultado)
    estado.salvar(args.estado)

    texto = resumo(janela, resultado)
    print(texto)
    destino = os.getenv("GITHUB_STEP_SUMMARY")
    if destino:
        with open(destino, "a", encoding="utf-8") as arquivo:
            arquivo.write(texto)
    for mensagem in novos + resolvidos:
        enviar(f"CULTIVA produção\n{mensagem}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
