"""Linha de comando da comparação de modelos locais (issue #55).

    uv run python -m src.evaluation.modelo_local congelar
    uv run python -m src.evaluation.modelo_local gerar [--modelos qwen2.5:7b ...]
    uv run python -m src.evaluation.modelo_local ferramentas [--modelos ...]
    uv run python -m src.evaluation.modelo_local bertscore [--modelos ...]   # uv sync --group modelo-local
    uv run python -m src.evaluation.modelo_local relatorio
    # Juiz às cegas por subagentes do Claude (ver cego.py)
    uv run python -m src.evaluation.modelo_local exportar-cego --fase s1|finalistas|concordancia
    uv run python -m src.evaluation.modelo_local importar-cego --fase s1|finalistas|concordancia
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import List

from src.evaluation.modelo_local import cego, config, entradas, ferramentas, geracao, relatorio


def _modelos(args: argparse.Namespace) -> List[str]:
    return args.modelos or config.CANDIDATOS


def _bertscore(modelos: List[str]) -> None:
    from src.evaluation.modelo_local.metricas import bertscore, texto_completo

    casos = {c["id"]: c for c in entradas.carregar()}
    for modelo in modelos:
        destino = geracao.arquivo_do_modelo(modelo, "bertscore")
        destino.parent.mkdir(parents=True, exist_ok=True)
        feitos = {(x["id"], x["semente"]) for x in geracao.ler_jsonl(destino)}
        pendentes = [g for g in geracao.ler_jsonl(geracao.arquivo_do_modelo(modelo))
                     if g.get("esquema_valido") and (g["id"], g["semente"]) not in feitos
                     and casos.get(g["id"], {}).get("trechos")]
        if not pendentes:
            continue
        respostas = [texto_completo(json.loads(g["conteudo"])) for g in pendentes]
        referencias = [[t["texto"] for t in casos[g["id"]]["trechos"]] for g in pendentes]
        with destino.open("a", encoding="utf-8") as saida:
            for g, nota in zip(pendentes, bertscore(respostas, referencias)):
                saida.write(json.dumps({"id": g["id"], "semente": g["semente"], **nota}) + "\n")
        print(f"{modelo}: BERTScore de {len(pendentes)} respostas.")


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Comparação de modelos locais (issue #55).")
    sub = parser.add_subparsers(dest="comando", required=True)
    sub.add_parser("congelar")
    for nome in ("gerar", "ferramentas", "bertscore", "relatorio"):
        p = sub.add_parser(nome)
        p.add_argument("--modelos", nargs="+")
        p.add_argument("--sementes", nargs="+", type=int, default=None)
    for nome in ("exportar-cego", "importar-cego"):
        p = sub.add_parser(nome)
        p.add_argument("--fase", required=True, choices=["s1", "finalistas", "concordancia"])
        p.add_argument("--modelos", nargs="+")
    args = parser.parse_args(argv)

    if args.comando == "congelar":
        dados = entradas.congelar()
        print(f"{len(dados['casos'])} prompts congelados; {len(dados['fora_da_sintese'])} fora da síntese.")
    elif args.comando == "gerar":
        casos = entradas.carregar()
        for modelo in _modelos(args):
            print(f"Gerando com {modelo}...", flush=True)
            geracao.gerar(modelo, casos, args.sementes or config.SEMENTES)
    elif args.comando == "ferramentas":
        for modelo in _modelos(args):
            print(f"Ferramentas com {modelo}...", flush=True)
            ferramentas.executar(modelo, args.sementes or config.SEMENTES)
    elif args.comando == "bertscore":
        _bertscore(_modelos(args))
    elif args.comando == "exportar-cego":
        if args.fase == "s1":
            modelos, sementes = _modelos(args), config.SEMENTES_JUIZ_TODOS
        elif args.fase == "finalistas":
            modelos = relatorio.montar(_modelos(args))["classificacao"][:2]
            sementes = config.SEMENTES_JUIZ_FINALISTAS
            print(f"Finalistas: {modelos}")
        else:
            modelos, sementes = _modelos(args), config.SEMENTES
        print(json.dumps(cego.exportar(args.fase, modelos, sementes), ensure_ascii=False, indent=1))
    elif args.comando == "importar-cego":
        print(json.dumps(cego.importar(args.fase), ensure_ascii=False, indent=1))
    elif args.comando == "relatorio":
        relatorio.gravar(_modelos(args))
        print(config.RESULTADOS_MD_PATH.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
