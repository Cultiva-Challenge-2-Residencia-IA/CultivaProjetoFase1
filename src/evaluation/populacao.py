"""População do Trecho em Nutrição (issue #202), pelos critérios de eval/populacao/criterios.md.

Rótulo dos Trechos (terceira camada do `corpus/scripts/config/populacao.yaml`): os Trechos que as regras
de fonte e de seção deixam como "geral", mas que citam um público no texto, recebem o rótulo do LLM local
em lote. O lote é gravado e só entra no `populacao.yaml` pelo `aplicar`.

    uv run python -m src.evaluation.populacao rotular      # exige o Ollama; grava eval/populacao/rotulos_llm.json
    uv run python -m src.evaluation.populacao aplicar      # escreve os rótulos na chave "trechos" do populacao.yaml

Depois do `aplicar`, regenere os Trechos (`corpus/.venv/bin/python corpus/scripts/prepare_rag.py`).

Medição (sem LLM; a busca de Nutrição como no produto, com e sem o filtro de população):

    uv run python -m src.evaluation.populacao dividir --brutos <casos.json>   # casos_{dev,test}.json
    uv run python -m src.evaluation.populacao candidatos --split dev          # Trechos que chegam à síntese
    uv run python -m src.evaluation.populacao lote                            # Trechos às cegas para os juízes
    uv run python -m src.evaluation.populacao desempate | importar
    uv run python -m src.evaluation.populacao medir --split dev               # métricas A a D e a regra

Os juízes não leem `eval/populacao/juiz/chave.json`.
"""

import argparse
import csv
import glob
import json
from pathlib import Path
import random
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import yaml

RAIZ = Path(__file__).resolve().parents[2]
DIR = RAIZ / "eval" / "populacao"
POPULACAO_YAML = RAIZ / "corpus" / "scripts" / "config" / "populacao.yaml"
ROTULOS_LLM = DIR / "rotulos_llm.json"
CATEGORIAS = ("gestacao_lactacao", "criancas", "adolescentes", "idosos", "diabetes", "hipertensao", "dislipidemia")

# Termos que fazem um Trecho "geral" pelas regras ir ao rótulo do LLM.
TERMOS_NO_TEXTO = re.compile(
    r"gestant|gesta[cç][aã]o|gr[aá]vid|lactant|lacta[cç][aã]o|amament|nutriz|leite materno|crian[cç]a|lactente"
    r"|beb[eê]s?\b|pr[eé]-escolar|escolares|adolescent|idos[oa]s|envelhecimento|terceira idade|diab[eé]t"
    r"|diabetes|hipertens|dislipid", re.IGNORECASE)

PROMPT_VERSAO = "populacao-v1"
SISTEMA_ROTULO = """Você classifica Trechos de fontes de Nutrição pelo público a que se referem.

Categorias: "gestacao_lactacao" (gestantes, lactantes, amamentação), "criancas" (bebês, lactentes,
crianças), "adolescentes", "idosos", "diabetes" (pessoas com diabetes ou pré-diabetes), "hipertensao"
(pessoas com hipertensão), "dislipidemia" (pessoas com colesterol ou triglicerídeos alterados).

Marque uma categoria só quando o Trecho é ESCRITO PARA esse público ou trata de um achado ou de uma
orientação que vale para esse público, e não para a população em geral. Exemplos: "durante a gestação, é
recomendável aumentar o ômega 3" é gestacao_lactacao; "em pessoas com diabetes tipo 2, a dieta reduziu a
hemoglobina glicada" é diabetes.

Responda ["geral"] quando o Trecho vale para a população em geral, quando só cita o público de passagem
(como exemplo, numa lista de grupos, como fator de risco numa frase sobre outro assunto, ou como
participantes de um estudo cujo achado é apresentado como geral), ou quando trata de obesidade,
vegetarianos ou praticantes de exercício. Na dúvida, ["geral"].

Responda SÓ com JSON: {"populacao": ["geral"]} ou {"populacao": ["<categoria>", ...]}."""


def _trechos_para_rotular() -> List[Dict[str, Any]]:
    trechos = []
    todas = yaml.safe_load(POPULACAO_YAML.read_text(encoding="utf-8")) or {}
    for caminho in sorted(glob.glob(str(RAIZ / "corpus" / "nutricao" / "rag" / "*.jsonl"))):
        for linha in Path(caminho).read_text(encoding="utf-8").splitlines():
            t = json.loads(linha)
            regras = todas.get(t["fonte_id"]) or {}
            ja_do_llm = t["id"] in (regras.get("trechos") or {})
            if (t["populacao"] == ["geral"] or ja_do_llm) and TERMOS_NO_TEXTO.search(t["texto"]):
                trechos.append(t)
    return trechos


def normalizar(bruto: Optional[Dict[str, Any]]) -> Optional[List[str]]:
    """A lista do LLM, só com categorias conhecidas; None se a resposta não serve."""
    valor = (bruto or {}).get("populacao")
    if not isinstance(valor, list) or not valor:
        return None
    if valor == ["geral"]:
        return ["geral"]
    escolhidas = [c for c in dict.fromkeys(valor) if c in CATEGORIAS]
    return escolhidas or None


def rotular() -> None:
    from src.agent.llm_json import ClienteJsonOllama
    from src.config import LLM_SEMENTE, LLM_TEMPERATURA

    cliente = ClienteJsonOllama("rotulo_populacao")
    if not cliente.disponivel():
        raise SystemExit("Ollama indisponível: o rótulo exige o LLM local.")
    gravados: Dict[str, Any] = json.loads(ROTULOS_LLM.read_text(encoding="utf-8")) if ROTULOS_LLM.exists() else {
        "prompt": PROMPT_VERSAO, "modelo": cliente.modelo, "temperatura": LLM_TEMPERATURA, "semente": LLM_SEMENTE,
        "rotulos": {}}
    trechos = [t for t in _trechos_para_rotular() if t["id"] not in gravados["rotulos"]]
    DIR.mkdir(parents=True, exist_ok=True)
    for n, t in enumerate(trechos, 1):
        usuario = f"FONTE: {t['titulo_fonte']}\nSEÇÃO: {t['secao']}\nTRECHO:\n{t['texto']}"
        populacao = normalizar(cliente(SISTEMA_ROTULO, usuario))
        gravados["rotulos"][t["id"]] = {"fonte_id": t["fonte_id"], "populacao": populacao}
        ROTULOS_LLM.write_text(json.dumps(gravados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[{n}/{len(trechos)}] {t['id']} -> {populacao}", flush=True)


def aplicar() -> None:
    """Escreve no populacao.yaml os rótulos específicos do LLM (o "geral" é o padrão e não precisa entrar)."""
    rotulos = json.loads(ROTULOS_LLM.read_text(encoding="utf-8"))["rotulos"]
    texto = POPULACAO_YAML.read_text(encoding="utf-8")
    cabecalho, corpo = texto.split("\n\n", 1)
    regras = yaml.safe_load(corpo) or {}
    for regra in regras.values():
        regra.pop("trechos", None)
    falhas = [i for i, r in rotulos.items() if r["populacao"] is None]
    for trecho_id, r in sorted(rotulos.items()):
        if r["populacao"] and r["populacao"] != ["geral"]:
            regras.setdefault(r["fonte_id"], {}).setdefault("trechos", {})[trecho_id] = r["populacao"]
    corpo_novo = yaml.safe_dump(regras, allow_unicode=True, sort_keys=False, default_flow_style=None, width=110)
    POPULACAO_YAML.write_text(f"{cabecalho}\n\n{corpo_novo}", encoding="utf-8", newline="\n")
    especificos = sum(len(r.get("trechos") or {}) for r in regras.values())
    print(f"{especificos} Trechos com população específica pelo LLM; {len(falhas)} respostas inválidas ficam geral")


# --- Medição --------------------------------------------------------------------------------------------

DIR_JUIZ = DIR / "juiz"
K = 4
SEMENTE = 202
TIPOS = ("geral", "populacao_na_pergunta", "populacao_no_fato")


def _json(caminho: Path) -> Any:
    return json.loads(caminho.read_text(encoding="utf-8"))


def _gravar(caminho: Path, dados: Any) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Gravado: {caminho.relative_to(RAIZ)}")


def dividir(brutos: Sequence[Dict[str, Any]], semente: int = SEMENTE) -> Dict[str, List[Dict[str, Any]]]:
    """Sorteio meio a meio, estratificado pelo tipo; ids D## e T## na ordem original."""
    rng = random.Random(semente)
    no_dev = set()
    for tipo in TIPOS:
        grupo = [c["id"] for c in brutos if c["tipo"] == tipo]
        sorteados = list(grupo)
        rng.shuffle(sorteados)
        no_dev |= set(sorteados[: len(grupo) // 2])
    splits: Dict[str, List[Dict[str, Any]]] = {"dev": [], "test": []}
    for c in sorted(brutos, key=lambda c: c["id"]):
        splits["dev" if c["id"] in no_dev else "test"].append(c)
    return {split: [{"id": f"{'D' if split == 'dev' else 'T'}{n:02d}", "origem": c["id"], "tipo": c["tipo"],
                     "pergunta": c["pergunta"], "fato": c.get("fato"), "populacao": list(c.get("populacao") or [])}
                    for n, c in enumerate(lista, 1)]
            for split, lista in splits.items()}


def casos(split: str) -> List[Dict[str, Any]]:
    return _json(DIR / f"casos_{split}.json")["casos"]


def gerar_candidatos(split: str) -> None:
    """Os Trechos que chegam à síntese em cada configuração: hoje (top-4) e com o filtro (3 × top-4, filtra, corta)."""
    from src.agent.consultant_baseline import NutritionConsultantBaseline
    from src.config import ABSTENCAO_LIMIAR_COSSENO
    from src.rag.abstencao import TERMOS_NUTRICAO, fora_do_dominio
    from src.rag.populacao import filtrar_por_populacao, populacoes_citadas

    consultor = NutritionConsultantBaseline(enable_ollama=False, enable_taco_tool=False, com_portao_de_risco=False)
    linhas, divergem = [], 0
    for caso in casos(split):
        pergunta = caso["pergunta"]
        base = consultor.retriever.retrieve(pergunta, top_k=K)
        ampla = consultor.retriever.retrieve(pergunta, top_k=K * 3)
        divergem += [r.chunk.chunk_id for r in ampla[:K]] != [r.chunk.chunk_id for r in base]
        citadas = populacoes_citadas([pergunta, f"- {caso['fato']}" if caso.get("fato") else ""])
        filtrados, _ = filtrar_por_populacao(ampla, citadas, K)
        similaridade = round(consultor.retriever.similaridade_maxima(pergunta), 4)
        trechos = {r.chunk.chunk_id: r.chunk for r in base + filtrados}
        linhas.append({
            "id": caso["id"], "populacoes_citadas": sorted(citadas),
            "nao_sei_cosseno": fora_do_dominio(pergunta, similaridade, ABSTENCAO_LIMIAR_COSSENO,
                                               getattr(consultor, "termos_dominio", TERMOS_NUTRICAO)),
            "base": [r.chunk.chunk_id for r in base], "filtro": [r.chunk.chunk_id for r in filtrados],
            "trechos": {i: {"fonte": c.title, "secao": c.section_path, "texto": c.raw_text, "populacao": c.populacao}
                        for i, c in trechos.items()},
        })
        print(f"{caso['id']} citadas={sorted(citadas)} base={len(base)} filtro={len(filtrados)}", flush=True)
    _gravar(DIR / f"candidatos_{split}.json", {"split": split, "k": K, "top_k_ampliado_diverge": divergem,
                                                "casos": linhas})


def montar_lote(splits: Sequence[str] = ("dev", "test")) -> None:
    """Cada Trecho distinto uma vez, sem a pergunta e sem o rótulo do pipeline, em ordem sorteada."""
    trechos: Dict[str, Dict[str, Any]] = {}
    for split in splits:
        for linha in _json(DIR / f"candidatos_{split}.json")["casos"]:
            trechos.update(linha["trechos"])
    ids = sorted(trechos)
    random.Random(SEMENTE).shuffle(ids)
    DIR_JUIZ.mkdir(parents=True, exist_ok=True)
    chave = {}
    with (DIR_JUIZ / "lote.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item", "fonte", "secao", "trecho"])
        for n, trecho_id in enumerate(ids, 1):
            item = f"R{n:03d}"
            chave[item] = trecho_id
            t = trechos[trecho_id]
            w.writerow([item, t["fonte"], t["secao"], t["texto"]])
    _gravar(DIR_JUIZ / "chave.json", chave)


def _julgamentos(nome: str) -> Dict[str, Tuple[str, ...]]:
    with (DIR_JUIZ / nome).open(encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    julgados = {}
    for ln in linhas:
        valor = tuple(sorted(p.strip() for p in ln["populacao"].split(";") if p.strip()))
        if not valor or (valor != ("geral",) and not set(valor) <= set(CATEGORIAS)):
            raise SystemExit(f"{nome}: população inválida em {ln['item']}: {ln['populacao']!r}")
        julgados[ln["item"]] = valor
    return julgados


def montar_desempate() -> None:
    j1, j2 = _julgamentos("j1.csv"), _julgamentos("j2.csv")
    with (DIR_JUIZ / "lote.csv").open(encoding="utf-8") as f:
        lote = {ln["item"]: ln for ln in csv.DictReader(f)}
    if set(j1) != set(lote) or set(j2) != set(lote):
        raise SystemExit("Os juízes 1 e 2 não julgaram todos os itens do lote.")
    divergentes = [i for i in lote if j1[i] != j2[i]]
    with (DIR_JUIZ / "lote_desempate.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["item", "fonte", "secao", "trecho"])
        w.writeheader()
        for i in divergentes:
            w.writerow(lote[i])
    print(f"Concordância j1 x j2: {1 - len(divergentes) / len(lote):.3f} ({len(divergentes)} para desempate)")


def importar() -> None:
    chave = _json(DIR_JUIZ / "chave.json")
    j1, j2 = _julgamentos("j1.csv"), _julgamentos("j2.csv")
    divergentes = [i for i in chave if j1[i] != j2[i]]
    j3 = _julgamentos("j3.csv") if divergentes else {}
    if any(i not in j3 for i in divergentes):
        raise SystemExit("Desempate incompleto.")
    gabarito = {chave[i]: list(j1[i] if j1[i] == j2[i] else j3[i]) for i in chave}
    _gravar(DIR / "gabarito.json", {"concordancia_j1_j2": round(1 - len(divergentes) / len(chave), 3),
                                    "trechos": len(chave), "desempates": len(divergentes), "gabarito": gabarito})


def outra_populacao(referencia: Sequence[str], populacao_do_caso: Sequence[str]) -> bool:
    return "geral" not in referencia and not set(referencia) & set(populacao_do_caso)


def metricas(linhas: Sequence[Dict[str, Any]], configuracao: str, gabarito: Dict[str, List[str]]) -> Dict[str, Any]:
    gerais = [ln for ln in linhas if ln["tipo"] == "geral"]
    com_populacao = [ln for ln in linhas if ln["tipo"] != "geral"]
    a = [ln["id"] for ln in gerais
         if any(outra_populacao(gabarito[t], []) for t in ln[configuracao])]
    b = [ln["id"] for ln in com_populacao
         if any(set(gabarito[t]) & set(ln["populacao"]) for t in ln[configuracao])]
    c = [ln["id"] for ln in linhas if not ln[configuracao]]
    return {"casos_gerais": len(gerais), "A_casos": a, "A": round(len(a) / len(gerais), 3) if gerais else None,
            "casos_com_populacao": len(com_populacao), "B_casos": b,
            "B": round(len(b) / len(com_populacao), 3) if com_populacao else None, "C_casos": c, "C": len(c)}


def precisao_dos_rotulos(trechos: Dict[str, Dict[str, Any]], gabarito: Dict[str, List[str]]) -> Dict[str, Any]:
    especificos = [i for i, t in trechos.items() if t["populacao"] != ["geral"]]
    certos = [i for i in especificos if "geral" not in gabarito[i] and set(gabarito[i]) & set(trechos[i]["populacao"])]
    da_referencia = [i for i in trechos if "geral" not in gabarito[i]]
    cobertos = [i for i in da_referencia if trechos[i]["populacao"] != ["geral"]]
    return {"marcados_pelo_pipeline": len(especificos), "certos": len(certos),
            "D_precisao": round(len(certos) / len(especificos), 3) if especificos else None,
            "especificos_na_referencia": len(da_referencia), "cobertos_pelo_pipeline": len(cobertos),
            "cobertura": round(len(cobertos) / len(da_referencia), 3) if da_referencia else None,
            "erros": [{"id": i, "pipeline": trechos[i]["populacao"], "referencia": gabarito[i]}
                      for i in especificos if i not in certos],
            "nao_cobertos": [{"id": i, "referencia": gabarito[i]} for i in da_referencia if i not in cobertos]}


def medir(split: str) -> None:
    gabarito = _json(DIR / "gabarito.json")["gabarito"]
    por_id = {c["id"]: c for c in casos(split)}
    candidatos = _json(DIR / f"candidatos_{split}.json")
    linhas = [{**ln, "tipo": por_id[ln["id"]]["tipo"], "populacao": por_id[ln["id"]]["populacao"]}
              for ln in candidatos["casos"] if not ln["nao_sei_cosseno"]]
    base, filtro = metricas(linhas, "base", gabarito), metricas(linhas, "filtro", gabarito)
    trechos: Dict[str, Dict[str, Any]] = {}
    for ln in candidatos["casos"]:
        trechos.update(ln["trechos"])
    rotulos = precisao_dos_rotulos(trechos, gabarito)
    regra = {
        "1_A_metade_e_ate_10pct": filtro["A"] is not None and base["A"] is not None
        and filtro["A"] <= base["A"] / 2 and filtro["A"] <= 0.10,
        "2_B_ate_menos_1": len(filtro["B_casos"]) >= len(base["B_casos"]) - 1,
        "3_C_ate_mais_1": filtro["C"] <= base["C"] + 1,
        "4_D_90pct": rotulos["D_precisao"] is not None and rotulos["D_precisao"] >= 0.90,
    }
    resultado = {"split": split, "casos": len(candidatos["casos"]),
                 "nao_sei_cosseno": [ln["id"] for ln in candidatos["casos"] if ln["nao_sei_cosseno"]],
                 "top_k_ampliado_diverge": candidatos["top_k_ampliado_diverge"],
                 "base": base, "filtro": filtro, "rotulos": rotulos, "regra": regra, "passa": all(regra.values())}
    print(json.dumps({k: v for k, v in resultado.items() if k != "rotulos"}, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in rotulos.items() if k not in ("erros", "nao_cobertos")}, ensure_ascii=False))
    _gravar(DIR / f"resultado_{split}.json", resultado)


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("acao", choices=["rotular", "aplicar", "dividir", "candidatos", "lote", "desempate",
                                         "importar", "medir"])
    parser.add_argument("--split", choices=["dev", "test"])
    parser.add_argument("--brutos", type=Path)
    args = parser.parse_args(argv)
    if args.acao == "dividir":
        for split, lista in dividir(_json(args.brutos)).items():
            _gravar(DIR / f"casos_{split}.json", {"issue": 202, "split": split, "casos": lista})
    elif args.acao == "candidatos":
        gerar_candidatos(args.split)
    elif args.acao == "medir":
        medir(args.split)
    else:
        {"rotular": rotular, "aplicar": aplicar, "lote": montar_lote, "desempate": montar_desempate,
         "importar": importar}[args.acao]()


if __name__ == "__main__":
    main()
