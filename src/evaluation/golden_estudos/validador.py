"""Validação determinística do golden set de Estudos."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from src.config import CORPUS_MANIFEST_PATH, CORPUS_RAG_DIR_ESTUDOS, PROJECT_ROOT
from src.evaluation.golden_saude_fisica.validador import (
    ResultadoValidacao,
    validar_golden as _validar_golden_base,
)

GOLDEN_ESTUDOS_DIR = PROJECT_ROOT / "eval" / "golden" / "estudos"
SCHEMA_PATH = GOLDEN_ESTUDOS_DIR / "caso.schema.json"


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
    return _validar_golden_base(
        diretorio=base_dir,
        incluir_test=incluir_test,
        schema_path=base_dir / "caso.schema.json",
        manifest_path=manifest_path,
        rag_dir=rag_dir,
        prefixo_id="est",
    )
