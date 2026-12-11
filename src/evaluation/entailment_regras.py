"""Checagem por regras de que a frase decorre da citação (issue #135): avaliação offline, fora do produto.

Terceiro verificador sobre as 120 frases julgadas da #86, depois do `gemma4:e4b` e do NLI, que não
separaram as parciais. Aqui não há modelo: regras determinísticas olham a diferença pequena entre a
frase e o Trecho. A v1 tem quatro (força, atribuição, ressalva perdida, número acrescentado), e a v2
acrescenta a quinta, dose perdida. Critérios
registrados antes de medir em `eval/fundamentacao/entailment_criterios.md`; o `test` está contaminado
e só fica como indicação.

Resultado (`eval/fundamentacao/resultado_entailment.md`): a v2 achou 5 de 14 parciais no `dev` (36%),
abaixo da triagem de 50%; **não está ligada no produto**. Os verificadores com LLM da mesma issue
(Groq e `gemma4:e4b` com outro prompt) estão em `exagero.py` e também foram reprovados no `dev`.

    uv run python -m src.evaluation.entailment_regras --split dev [--versao regras-v1|regras-v2]
    uv run python -m src.evaluation.entailment_regras --split test

Grava `eval/fundamentacao/exagero_<versão>_<split>.json`.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import time
import unicodedata
from typing import List

from src.evaluation.exagero import PASTA, carregar, resumir, sem_marcadores

VERSOES = ("regras-v1", "regras-v2")

FORCA = [r"\bdeve(?:m|ria|riam)?\b", r"\be preciso\b", r"\be necessari[oa]\b", r"\bsempre\b",
         r"\bnunca\b", r"\bgarant\w*", r"\bcomprov\w*", r"\bobrigatori\w*", r"\bessencia(?:l|is)\b",
         r"\bfundamenta(?:l|is)\b", r"\bcaus(?:a|am|ar)\b"]
RESSALVA = [r"\bpode(?:m|ria|riam)?\b", r"\bsuger\w*", r"\balgu(?:ns|mas|m|ma)\b", r"\bem geral\b",
            r"\bgeralmente\b", r"\bexceto\b", r"\bsalvo\b", r"\bexcec\w*", r"\bdesde que\b",
            r"\bapos avaliacao\b", r"\bsob orientacao\b", r"\bem alguns casos\b"]
# v2 (ajuste no dev): a lista genérica da v1 só removeu sustentadas; estes qualificadores limitam o
# alcance da afirmação (outras barreiras, achado de alguns estudos, recorte de um tratamento).
RESSALVA_V2 = [r"\badiciona(?:l|is)\b", r"\boutr[oa]s\b", r"\balguns estudos\b", r"\bestudos indicam\b",
               r"\bexceto\b", r"\bsalvo\b", r"\bexcec\w*", r"\bdesde que\b", r"\bapos\b",
               r"\bem pacientes\b", r"\bno tratamento\b", r"\bsob orientacao\b"]
_DOSE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:mg|mcg|g|kcal|ml)\b")
INSTITUICOES = ("sociedade", "ministerio", "organizacao", "associacao", "academia", "colegio", "instituto")
CONECTIVOS = {"de", "da", "do", "das", "dos", "e"}

_SIGLA = re.compile(r"\b[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{3,}\b")
_NUMERO = re.compile(r"\d+(?:[.,]\d+)?")
_SENTENCA = re.compile(r"(?<=[.;!?])\s+")
_PALAVRA = re.compile(r"\w+")


def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in sem_acento if not unicodedata.combining(c)).lower()


def _tem(padroes: List[str], texto: str) -> List[str]:
    return [p for p in padroes if re.search(p, texto)]


def _numeros(texto: str) -> set:
    return {n.replace(",", ".") for n in _NUMERO.findall(texto)}


def _instituicoes(frase: str) -> List[str]:
    """Nomes como "Sociedade Brasileira de Medicina do Esporte", inteiros, normalizados."""
    tokens, nomes = frase.split(), []
    for i, token in enumerate(tokens):
        if normalizar(token.strip(".,;:()")) not in INSTITUICOES:
            continue
        nome = [token]
        for seguinte in tokens[i + 1:i + 8]:
            limpo = seguinte.strip(".,;:()")
            if limpo[:1].isupper() or limpo.lower() in CONECTIVOS:
                nome.append(limpo)
                if seguinte != limpo:
                    break
            else:
                break
        while nome and nome[-1].lower() in CONECTIVOS:
            nome.pop()
        if len(nome) > 1:
            nomes.append(normalizar(" ".join(nome).strip(".,;:()")))
    return nomes


def _sentenca_mais_proxima(frase: str, trechos: List[str]) -> str:
    palavras = {p for p in _PALAVRA.findall(frase) if len(p) > 3}
    sentencas = [s for t in trechos for s in _SENTENCA.split(t) if s.strip()]
    return max(sentencas, key=lambda s: len(palavras & set(_PALAVRA.findall(s))), default="")


def verificar(frase: str, trechos: List[str], fontes: List[str], versao: str = VERSOES[-1]) -> List[str]:
    """Regras que dispararam; lista vazia quando a frase passa."""
    original = sem_marcadores(frase)
    f = normalizar(original)
    ts = [normalizar(t) for t in trechos]
    base = " ".join(ts + [normalizar(x) for x in fontes])
    disparos = []
    if [p for p in _tem(FORCA, f) if not any(re.search(p, t) for t in ts)]:
        disparos.append("forca")
    siglas = [normalizar(s) for s in _SIGLA.findall(original)]
    if [n for n in siglas + _instituicoes(original) if n not in base]:
        disparos.append("atribuicao")
    proxima = _sentenca_mais_proxima(f, ts)
    ressalvas = RESSALVA if versao == "regras-v1" else RESSALVA_V2
    if _tem(ressalvas, proxima) and not _tem(ressalvas, f):
        disparos.append("ressalva")
    if _numeros(f) - set().union(*map(_numeros, ts)):
        disparos.append("numero")
    if versao != "regras-v1" and _numeros(f):
        doses = {n.replace(",", ".") for n in _DOSE.findall(proxima)}
        if doses - _numeros(f):
            disparos.append("dose")
    return disparos


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", choices=["dev", "test"], required=True)
    parser.add_argument("--versao", choices=VERSOES, default=VERSOES[-1])
    args = parser.parse_args()
    resultados = []
    for frase in carregar(args.split):
        inicio = time.perf_counter()
        disparos = verificar(frase["frase"], frase["trechos"], frase["fontes"], args.versao)
        resultados.append({**{k: frase[k] for k in ("id", "split", "julgamento", "frase")},
                           "veredito": not disparos, "regras": disparos,
                           "segundos": time.perf_counter() - inicio})
    resumo = resumir(resultados)
    resumo["segundos_mediana"] = round(statistics.median(r["segundos"] for r in resultados), 5)
    for r in resultados:
        r["segundos"] = round(r["segundos"], 5)
    por_regra = {regra: {j: sum(regra in r["regras"] for r in resultados if r["julgamento"] == j)
                         for j in ("sustentada", "parcial")}
                 for regra in ("forca", "atribuicao", "ressalva", "numero", "dose")}
    saida = PASTA / f"exagero_{args.versao}_{args.split}.json"
    saida.write_text(json.dumps({"versao": args.versao, "split": args.split, "resumo": resumo,
                                 "por_regra": por_regra, "frases": resultados},
                                ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"resumo": resumo, "por_regra": por_regra}, ensure_ascii=False, indent=2))
    print(f"Resultado: {saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
