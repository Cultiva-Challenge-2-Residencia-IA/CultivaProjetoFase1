"""O filtro de caminhos do job de gates (.github/workflows/ci.yml) cobre o que o benchmark e o gate usam.

Se um módulo importado pelo benchmark ou pelo gate ficar de fora do filtro, um PR que mude esse
módulo pularia os gates sem que ninguém percebesse.
"""

import json
from pathlib import Path
import re
import subprocess
import sys

import yaml

RAIZ = Path(__file__).resolve().parents[1]

# Módulos que o job de gates roda (.github/workflows/ci.yml, job avaliacao).
MODULOS_DOS_GATES = [
    "src.evaluation.run_benchmark",
    "src.evaluation.gate",
    "src.evaluation.benchmark_respostas",
    "src.retrieval.precalcular_vetores",
]
# Arquivos de teste que o job de gates roda.
TESTES_DOS_GATES = ["tests/test_avaliacao_respostas.py"]


def _padroes_do_filtro():
    workflow = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    passo = next(p for p in workflow["jobs"]["mudancas"]["steps"] if p.get("id") == "filtro")
    return yaml.safe_load(passo["with"]["filters"])["avaliacao"]


def _coberto(caminho, padroes):
    for padrao in padroes:
        if padrao.endswith("/**"):
            if caminho.startswith(padrao[:-2]):
                return True
        elif caminho == padrao:
            return True
    return False


def _arquivos_importados():
    codigo = (
        "import importlib, json, sys\n"
        f"for m in {MODULOS_DOS_GATES!r}:\n"
        "    importlib.import_module(m)\n"
        "print(json.dumps(sorted({getattr(m, '__file__', None) or '' for n, m in sys.modules.items()"
        " if n == 'src' or n.startswith('src.')})))\n"
    )
    saida = subprocess.run([sys.executable, "-c", codigo], cwd=RAIZ, capture_output=True, text=True, check=True)
    return [str(Path(a).resolve().relative_to(RAIZ)) for a in json.loads(saida.stdout) if a]


def test_padroes_do_filtro_sao_arquivos_ou_pastas_inteiras():
    for padrao in _padroes_do_filtro():
        assert "*" not in padrao.replace("/**", ""), padrao


def test_todo_modulo_importado_pelos_gates_esta_no_filtro():
    padroes = _padroes_do_filtro()
    fora = [a for a in _arquivos_importados() if not _coberto(a, padroes)]
    assert fora == [], f"módulos usados pelos gates fora do filtro do CI: {fora}"


def test_testes_rodados_pelos_gates_estao_no_filtro():
    padroes = _padroes_do_filtro()
    com_marca = [
        str(p.relative_to(RAIZ))
        for p in (RAIZ / "tests").glob("test_*.py")
        if re.search(r"^\s*(@pytest\.mark\.|pytestmark\s*=.*)embeddings_reais", p.read_text(encoding="utf-8"), re.M)
    ]
    for caminho in com_marca + TESTES_DOS_GATES + ["tests/conftest.py"]:
        assert _coberto(caminho, padroes), caminho


def test_gates_rodam_sempre_fora_de_pull_request():
    workflow = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    saida = workflow["jobs"]["mudancas"]["outputs"]["avaliacao"]
    assert "github.event_name != 'pull_request'" in saida
    assert workflow["jobs"]["avaliacao"]["if"] == "needs.mudancas.outputs.avaliacao == 'true'"
