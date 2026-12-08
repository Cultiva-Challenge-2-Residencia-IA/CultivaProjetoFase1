"""Pasta dos modelos do fastembed (issue #196): fora da pasta temporária, que o macOS limpa."""

from pathlib import Path

from src.config import pasta_dos_modelos


def test_sem_a_variavel_usa_uma_pasta_permanente_e_nao_a_temporaria(tmp_path):
    pasta = pasta_dos_modelos({}, casa=tmp_path)
    assert pasta == tmp_path / ".cache" / "fastembed"


def test_a_variavel_definida_vale_como_esta():
    # CI (.github/workflows/ci.yml) e deploy (infra/Dockerfile) definem FASTEMBED_CACHE_PATH.
    assert pasta_dos_modelos({"FASTEMBED_CACHE_PATH": "/app/modelos"}) == Path("/app/modelos")


def test_variavel_vazia_conta_como_ausente(tmp_path):
    assert pasta_dos_modelos({"FASTEMBED_CACHE_PATH": "  "}, casa=tmp_path) == tmp_path / ".cache" / "fastembed"
