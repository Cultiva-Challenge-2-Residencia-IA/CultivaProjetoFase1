"""Validação determinística do golden set de Estudos."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from jsonschema import Draft202012Validator

from src.config import CORPUS_MANIFEST_PATH, CORPUS_RAG_DIR_ESTUDOS, PROJECT_ROOT
from src.evaluation.golden_saude_fisica.validador import (
    ResultadoValidacao,
    _carregar_manifesto,
    _extrair_bloco_pagina,
    _normalizar_espacos,
    verificar_sobreposicao_splits,
)

GOLDEN_ESTUDOS_DIR = PROJECT_ROOT / "eval" / "golden" / "estudos"
SCHEMA_PATH = GOLDEN_ESTUDOS_DIR / "caso.schema.json"


def _carregar_trechos_estudos(rag_dir: Path = CORPUS_RAG_DIR_ESTUDOS) -> Dict[str, Dict[str, Any]]:
    trechos: Dict[str, Dict[str, Any]] = {}
    if not rag_dir.exists():
        return trechos
    for arquivo in sorted(rag_dir.glob("*.jsonl")):
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            if linha.strip():
                t = json.loads(linha)
                trechos[t["id"]] = t
    return trechos


def carregar_split(split: str, base_dir: Path = GOLDEN_ESTUDOS_DIR) -> Dict[str, Any]:
    caminho = base_dir / f"{split}.json"
    return json.loads(caminho.read_text(encoding="utf-8"))


def validar_golden(
    base_dir: Path = GOLDEN_ESTUDOS_DIR,
    manifest_path: Path = CORPUS_MANIFEST_PATH,
    rag_dir: Path = CORPUS_RAG_DIR_ESTUDOS,
    incluir_test: bool = False,
) -> ResultadoValidacao:
    """Valida schema, referências ao corpus e ausência de vazamento dev/test."""
    res = ResultadoValidacao()
    schema = json.loads((base_dir / "caso.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    manifesto = _carregar_manifesto(manifest_path)
    trechos = _carregar_trechos_estudos(rag_dir)
    md_cache: Dict[str, str] = {}

    splits = ("dev", "test") if incluir_test else ("dev",)
    dados_splits: Dict[str, List[Dict[str, Any]]] = {}

    for split in splits:
        arq = base_dir / f"{split}.json"
        if not arq.exists():
            res.erros.append(f"Arquivo ausente: {arq}")
            continue
        payload = json.loads(arq.read_text(encoding="utf-8"))
        for erro in validator.iter_errors(payload):
            caminho = ".".join(str(p) for p in erro.path) or "<raiz>"
            res.erros.append(f"[{split}] schema em {caminho}: {erro.message}")
        casos = payload.get("casos", [])
        dados_splits[split] = casos
        res.casos_por_split[split] = len(casos)

        ids_vistos: set[str] = set()
        for c in casos:
            cid = c["id"]
            if cid in ids_vistos:
                res.erros.append(f"[{split}] id duplicado: {cid}")
            ids_vistos.add(cid)

            rec = c.get("recuperacao")
            if c["tipo"] == "recuperacao" and not rec:
                res.erros.append(f"{cid}: tipo 'recuperacao' exige campo recuperacao preenchido.")
            if not rec:
                continue
            for ev in rec["evidencias"]:
                sid = ev["source_id"]
                fonte = manifesto.get(sid)
                if not fonte:
                    res.erros.append(f"{cid}: source_id '{sid}' não encontrado no manifest.yaml.")
                    continue
                tid = ev.get("trecho_id")
                if tid and tid not in trechos:
                    res.erros.append(f"{cid}: trecho_id '{tid}' não encontrado em {rag_dir}.")
                elif tid:
                    md_rel = fonte.get("markdown_path")
                    pagina = ev["localizador"].get("pagina_pdf")
                    if md_rel and pagina is not None:
                        if sid not in md_cache:
                            md_path = PROJECT_ROOT / md_rel
                            md_cache[sid] = md_path.read_text(encoding="utf-8") if md_path.exists() else ""
                        bloco = _extrair_bloco_pagina(md_cache[sid], pagina)
                        if bloco is None:
                            res.erros.append(f"{cid}: página PDF {pagina} ausente no Markdown de '{sid}'.")
                        else:
                            lit = _normalizar_espacos(ev["trecho_literal"])
                            bloco_norm = _normalizar_espacos(bloco)
                            if lit[:60] not in bloco_norm:
                                res.avisos.append(f"{cid}: início de trecho_literal não casou exatamente na p.{pagina} de '{sid}'.")

    if "dev" in dados_splits and "test" in dados_splits:
        res.erros.extend(verificar_sobreposicao_splits(dados_splits["dev"], dados_splits["test"]))
    return res
