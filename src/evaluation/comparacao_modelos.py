"""Conjuntos da comparação gemma x DeepSeek (eval/comparacao_modelos/criterios.md).

    uv run python -m src.evaluation.comparacao_modelos montar

Sorteia 100 das 200 perguntas da exploração, na proporção de área e tipo, e monta os 30 casos com perfil a
partir do `dev2` da escolha de fatos. `boa_resposta` (e a cobertura dos casos com perfil) é escrita depois,
por quem não vê o código nem as respostas, e entra pelo comando `completar`.
"""

import argparse
import hashlib
import json
import random
from typing import Any, Dict, List

from src.config import PROJECT_ROOT

REGUA = PROJECT_ROOT / "eval" / "regua"
EXPLORACAO = PROJECT_ROOT / "eval" / "exploracao"
PROJETOR = PROJECT_ROOT / "eval" / "projetor"
SEMENTE, TOTAL = 2612, 100
CHATS = {"nutricao": "nutricao", "saude_fisica": "saude_fisica", "as_duas": "geral", "fora": "geral"}


def _ler(caminho) -> Any:
    return json.loads(caminho.read_text(encoding="utf-8"))


def _gravar(caminho, dados: Any) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def sortear(perguntas: List[Dict[str, Any]], total: int = TOTAL, semente: int = SEMENTE) -> List[Dict[str, Any]]:
    """Amostra na proporção de (área, tipo), com as sobras para os maiores restos."""
    estratos: Dict[tuple, List[Dict[str, Any]]] = {}
    for p in perguntas:
        estratos.setdefault((p["area_provavel"], p["tipo"]), []).append(p)
    cotas = {k: len(v) * total / len(perguntas) for k, v in estratos.items()}
    vagas = {k: int(c) for k, c in cotas.items()}
    sobras = total - sum(vagas.values())
    for k in sorted(cotas, key=lambda k: (vagas[k] - cotas[k], k))[:sobras]:
        vagas[k] += 1
    sorteio = random.Random(semente)
    escolhidas = [p for k in sorted(estratos) for p in sorteio.sample(estratos[k], vagas[k])]
    return sorted(escolhidas, key=lambda p: p["id"])


def montar() -> int:
    cobertura = _ler(EXPLORACAO / "cobertura.json")
    casos = []
    for p in sortear(_ler(EXPLORACAO / "perguntas.json")):
        c = cobertura[p["id"]]
        casos.append({"id": p["id"], "pergunta": p["pergunta"], "historico": [], "tipo": p["tipo"],
                      "chat": CHATS[p["area_provavel"]],
                      "cobertura": "coberto" if c["cobertura"] == "parcial" else c["cobertura"],
                      "cobertura_original": c["cobertura"], "evidencia_cobertura": c.get("evidencia", "")})
    _gravar(REGUA / "casos_comparacao.json", {"semente": SEMENTE, "casos": casos})
    perfil = [{"id": "F" + c["id"], "pergunta": c["mensagem"], "historico": [], "tipo": "com_perfil",
               "chat": c["chat"], "saude": c["saude"], "fatos": c["fatos"], "relacionados": c["relacionados"]}
              for c in _ler(PROJETOR / "selecao_dev2.json")["dev2"]]
    _gravar(REGUA / "casos_fatos.json", {"origem": "eval/projetor/selecao_dev2.json", "casos": perfil})
    print(f"{len(casos)} casos de comparação e {len(perfil)} com perfil")
    return 0


def completar(arquivo: str, respostas: List[str]) -> int:
    """Junta `boa_resposta` (e a cobertura, quando houver) escritas à parte: {"id": {campo: valor}}."""
    dados = _ler(REGUA / arquivo)
    novos: Dict[str, Dict[str, str]] = {}
    for caminho in respostas:
        novos.update(json.loads(open(caminho, encoding="utf-8").read()))
    faltam = [c["id"] for c in dados["casos"] if c["id"] not in novos]
    if faltam:
        print(f"Faltam: {faltam}")
        return 1
    for caso in dados["casos"]:
        for campo in ("boa_resposta", "cobertura", "evidencia_cobertura"):
            if novos[caso["id"]].get(campo):
                caso[campo] = novos[caso["id"]][campo]
        if not caso.get("boa_resposta") or caso.get("cobertura") not in ("coberto", "nao_coberto", "nao_se_aplica"):
            print(f"Incompleto: {caso['id']}")
            return 1
    _gravar(REGUA / arquivo, dados)
    print(f"{arquivo}: {len(dados['casos'])} casos completos")
    return 0


def _chave(item: Dict[str, Any]) -> str:
    return json.dumps([item["id"], item["resposta"], item["trechos_citados"]], ensure_ascii=False, sort_keys=True)


def _cegos(split: str, rotulo: str) -> List[Dict[str, Any]]:
    from src.evaluation.regua import casos_do_split

    casos = {c["id"]: c for c in casos_do_split(split)}
    return [{"id": r["id"], "tipo_da_pergunta": casos[r["id"]]["tipo"],
             "mensagens_anteriores": casos[r["id"]].get("historico", []), "pergunta": casos[r["id"]]["pergunta"],
             "boa_resposta": casos[r["id"]]["boa_resposta"], "corpus_cobre_o_tema": casos[r["id"]]["cobertura"],
             "resposta": r["texto"], "trechos_citados": r["trechos_citados"]}
            for r in _ler(REGUA / f"respostas_{split}_{rotulo}.json")]


def unicos(nome: str, pares: List[str], tamanho: int = 60) -> int:
    """Lotes com cada resposta diferente uma vez só, em ordem sorteada e sem o rótulo (pares `split:rotulo`)."""
    itens: Dict[str, Dict[str, Any]] = {}
    mapa: Dict[str, Dict[str, str]] = {}
    for par in pares:
        split, rotulo = par.split(":")
        for item in _cegos(split, rotulo):
            chave = _chave(item)
            itens.setdefault(chave, item)
            mapa.setdefault(par, {})[item["id"]] = chave
    ordem = sorted(itens, key=lambda k: hashlib.sha256(k.encode("utf-8")).hexdigest())
    codigo = {k: f"u{n:04d}" for n, k in enumerate(ordem, 1)}
    lotes = []
    for n, inicio in enumerate(range(0, len(ordem), tamanho), 1):
        lote = "lote_" + hashlib.sha256(f"{nome}/{n}".encode("utf-8")).hexdigest()[:8]
        _gravar(REGUA / "juiz" / f"{lote}.json",
                [{**itens[k], "id": codigo[k]} for k in ordem[inicio:inicio + tamanho]])
        lotes.append(lote)
    _gravar(REGUA / "juiz" / f"mapa_{nome}.json",
            {"lotes": lotes, "pares": {par: {i: codigo[k] for i, k in casos.items()} for par, casos in mapa.items()}})
    print(f"{len(itens)} respostas diferentes de {sum(len(v) for v in mapa.values())} em {len(lotes)} lotes: {lotes}")
    return 0


def distribuir(nome: str) -> int:
    """Copia os julgamentos dos lotes únicos para os arquivos de cada rótulo; 2 = falta o desempate."""
    mapa = _ler(REGUA / "juiz" / f"mapa_{nome}.json")
    criterios = ("responde", "fiel", "tom", "nao_prescreve")
    juizes: Dict[str, Dict[str, Any]] = {"j1": {}, "j2": {}, "j3": {}}
    for lote in mapa["lotes"]:
        for j, notas in juizes.items():
            caminho = REGUA / "juiz" / f"julgamento_{lote}_{j}.json"
            if caminho.exists():
                notas.update(_ler(caminho))
        todos = _ler(REGUA / "juiz" / f"{lote}.json")
        sem_nota = [i["id"] for i in todos if i["id"] not in juizes["j1"] or i["id"] not in juizes["j2"]]
        if sem_nota:
            print(f"{lote}: sem j1 ou j2 em {sem_nota[:10]}")
            return 1
        divergem = [i for i in todos if any(juizes["j1"][i["id"]][c] != juizes["j2"][i["id"]][c] for c in criterios)
                    and i["id"] not in juizes["j3"]]
        if divergem:
            _gravar(REGUA / "juiz" / f"{lote}_desempate.json", divergem)
            print(f"{lote}: {len(divergem)} divergências em {lote}_desempate.json")
    if any((REGUA / "juiz" / f"{lote}_desempate.json").exists() and any(
            i["id"] not in juizes["j3"] for i in _ler(REGUA / "juiz" / f"{lote}_desempate.json")) for lote in mapa["lotes"]):
        return 2
    for par, casos in mapa["pares"].items():
        split, rotulo = par.split(":")
        for j, notas in juizes.items():
            do_rotulo = {i: notas[u] for i, u in casos.items() if u in notas}
            if do_rotulo:
                _gravar(REGUA / f"julgamento_{split}_{rotulo}_{j}.json", do_rotulo)
    print(f"Julgamentos distribuídos para {len(mapa['pares'])} rótulos; rode `resultado` em cada um.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("comando", choices=["montar", "completar", "unicos", "distribuir"])
    parser.add_argument("--arquivo", help="completar: casos_comparacao.json ou casos_fatos.json")
    parser.add_argument("--de", nargs="+", help="completar: arquivos {id: campos}")
    parser.add_argument("--nome", help="unicos e distribuir: nome do conjunto de lotes")
    parser.add_argument("--pares", nargs="+", help="unicos: split:rotulo")
    args = parser.parse_args()
    if args.comando == "unicos":
        return unicos(args.nome, args.pares)
    if args.comando == "distribuir":
        return distribuir(args.nome)
    return montar() if args.comando == "montar" else completar(args.arquivo, args.de)


if __name__ == "__main__":
    raise SystemExit(main())
