"""Os conjuntos de holdout (test) não mudam sem querer (substitui a trava por `git diff main` da #98).

A trava antiga era pulada no CI (sem a `main` local) e acusava mudanças já mescladas. Aqui o SHA-256
de cada holdout fica em `eval/holdouts.sha256.json`: mudar um holdout exige atualizar esse arquivo
no mesmo PR, o que aparece na revisão.
"""

import hashlib
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
REGISTRO = RAIZ / "eval/holdouts.sha256.json"


def test_holdouts_conferem_com_o_registro():
    esperados = json.loads(REGISTRO.read_text(encoding="utf-8"))["arquivos"]
    divergentes = [
        caminho for caminho, sha in esperados.items()
        if hashlib.sha256((RAIZ / caminho).read_bytes()).hexdigest() != sha
    ]
    assert not divergentes, (
        f"Holdout alterado: {divergentes}. Se a mudança é intencional, atualize eval/holdouts.sha256.json "
        "no mesmo PR e justifique na descrição.")
