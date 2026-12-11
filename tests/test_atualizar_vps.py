"""infra/atualizar.sh: sobe a tag nova e volta sozinho para a anterior se ela não ficar saudável.

O `docker` e o `sleep` são substituídos por scripts falsos num PATH de teste: o `docker` guarda a tag
subida pelo `compose up` e responde ao `inspect` com o estado configurado para essa tag.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]

DOCKER_FALSO = """#!/usr/bin/env bash
echo "$*" >> "$FAKE_DIR/chamadas.log"
case "$*" in
  *" up "*) printf '%s' "$CULTIVA_TAG" > "$FAKE_DIR/tag_no_ar" ;;
  *" ps -q"*) echo container-falso ;;
  inspect*)
    tag="$(cat "$FAKE_DIR/tag_no_ar")"
    for par in ${ESTADOS//,/ }; do
      if [ "${par%%=*}" = "$tag" ]; then echo "${par#*=}"; exit 0; fi
    done
    echo healthy ;;
  "image inspect"*) [ -n "${TEM_IMAGEM_LOCAL:-}" ] || exit 1 ;;
esac
exit 0
"""


@pytest.fixture
def ambiente(tmp_path):
    (tmp_path / "infra").mkdir()
    shutil.copy(RAIZ / "infra" / "atualizar.sh", tmp_path / "infra" / "atualizar.sh")
    bin_falso = tmp_path / "bin"
    bin_falso.mkdir()
    for nome, corpo in (("docker", DOCKER_FALSO), ("sleep", "#!/usr/bin/env bash\nexit 0\n")):
        (bin_falso / nome).write_text(corpo)
        (bin_falso / nome).chmod(0o755)
    falso = tmp_path / "falso"
    falso.mkdir()

    def rodar(*args, estados="", tem_imagem_local=False):
        env = {
            **os.environ,
            "PATH": f"{bin_falso}:{os.environ['PATH']}",
            "FAKE_DIR": str(falso),
            "ESTADOS": estados,
        }
        if tem_imagem_local:
            env["TEM_IMAGEM_LOCAL"] = "1"
        return subprocess.run(
            ["bash", str(tmp_path / "infra" / "atualizar.sh"), *args],
            capture_output=True, text=True, env=env,
        )

    rodar.raiz = tmp_path
    rodar.chamadas = lambda: (falso / "chamadas.log").read_text()
    rodar.tag_no_ar = lambda: (falso / "tag_no_ar").read_text()
    return rodar


def test_tag_saudavel_vira_a_atual_e_guarda_a_anterior(ambiente):
    (ambiente.raiz / "TAG_ATUAL").write_text("antiga\n")
    resultado = ambiente("nova")
    assert resultado.returncode == 0, resultado.stderr
    assert (ambiente.raiz / "TAG_ATUAL").read_text().strip() == "nova"
    assert (ambiente.raiz / "TAG_ANTERIOR").read_text().strip() == "antiga"
    assert ambiente.tag_no_ar() == "nova"
    assert "pull api" in ambiente.chamadas()


def test_tag_com_defeito_volta_para_a_anterior_e_falha(ambiente):
    (ambiente.raiz / "TAG_ATUAL").write_text("antiga\n")
    resultado = ambiente("nova", estados="nova=unhealthy")
    assert resultado.returncode == 1
    assert ambiente.tag_no_ar() == "antiga"
    assert (ambiente.raiz / "TAG_ATUAL").read_text().strip() == "antiga"
    assert "Voltou para antiga" in resultado.stdout


def test_primeira_vez_usa_a_imagem_construida_na_vps_como_destino_do_rollback(ambiente):
    resultado = ambiente("nova", estados="nova=unhealthy", tem_imagem_local=True)
    assert resultado.returncode == 1
    assert "tag cultiva-api:local" in ambiente.chamadas()
    assert ambiente.tag_no_ar() == "pre-ghcr"


def test_sem_tag_anterior_so_falha(ambiente):
    resultado = ambiente("nova", estados="nova=unhealthy")
    assert resultado.returncode == 1
    assert ambiente.tag_no_ar() == "nova"
    assert not (ambiente.raiz / "TAG_ATUAL").exists()


def test_reimplantar_a_mesma_tag_nao_sobrescreve_a_anterior(ambiente):
    (ambiente.raiz / "TAG_ATUAL").write_text("igual\n")
    (ambiente.raiz / "TAG_ANTERIOR").write_text("mais-antiga\n")
    assert ambiente("igual").returncode == 0
    assert (ambiente.raiz / "TAG_ANTERIOR").read_text().strip() == "mais-antiga"


@pytest.mark.parametrize("tag", ["../x", "a b", "a;b", "$(id)"])
def test_tag_invalida_e_recusada_sem_chamar_o_docker(ambiente, tag):
    resultado = ambiente(tag)
    assert resultado.returncode == 2
    assert not (ambiente.raiz.parent / "falso" / "chamadas.log").exists()
