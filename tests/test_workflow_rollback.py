"""O workflow de rollback (.github/workflows/rollback.yml) só roda à mão, na produção, junto com o Deploy.

Confere a estrutura do YAML; nada aqui chama a rede nem a VPS.
"""

from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
WORKFLOWS = RAIZ / ".github" / "workflows"


def _carregar(nome):
    workflow = yaml.safe_load((WORKFLOWS / nome).read_text(encoding="utf-8"))
    # O PyYAML lê a chave `on` como o booleano True.
    workflow["on"] = workflow.pop(True, workflow.get("on"))
    return workflow


def test_so_roda_a_mao_com_versao_anterior_por_padrao():
    gatilhos = _carregar("rollback.yml")["on"]
    assert list(gatilhos) == ["workflow_dispatch"]
    entradas = gatilhos["workflow_dispatch"]["inputs"]
    assert entradas["versao"]["type"] == "choice"
    assert entradas["versao"]["options"] == ["anterior", "outra tag"]
    assert entradas["versao"]["default"] == "anterior"
    assert entradas["tag"]["required"] is False


def test_rollback_usa_o_ambiente_producao_so_na_main_e_o_grupo_do_deploy():
    rollback = _carregar("rollback.yml")
    deploy = _carregar("deploy.yml")
    job = rollback["jobs"]["rollback"]
    assert job["environment"] == "producao"
    assert job["if"] == "${{ github.ref == 'refs/heads/main' }}"
    assert job["concurrency"]["group"] == deploy["concurrency"]["group"]
    assert job["concurrency"]["cancel-in-progress"] is False


def test_permissoes_minimas():
    rollback = _carregar("rollback.yml")
    assert rollback["permissions"] == {}
    assert rollback["jobs"]["versoes"]["permissions"] == {"actions": "read"}
    assert rollback["jobs"]["rollback"]["permissions"] == {"packages": "read"}


def test_nao_constroi_imagem_e_roda_o_atualizar_sh():
    passos = _carregar("rollback.yml")["jobs"]["rollback"]["steps"]
    usados = [p.get("uses", "") for p in passos]
    assert not any("build-push-action" in u or "setup-uv" in u for u in usados)
    comandos = "\n".join(p.get("run", "") for p in passos)
    assert "infra/atualizar.sh" in comandos
    assert "precalcular_vetores" not in comandos


def test_valida_a_tag_com_a_mesma_regra_do_atualizar_sh():
    regra = _carregar("rollback.yml")["env"]["TAG_VALIDA"]
    assert regra == "^[A-Za-z0-9_.-]+$"
    assert f'=~ {regra} ]]' in (RAIZ / "infra" / "atualizar.sh").read_text(encoding="utf-8")
