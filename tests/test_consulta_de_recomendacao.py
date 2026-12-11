"""Pergunta de tratamento em Saúde Física busca na linguagem de recomendação das diretrizes (#228)."""

import pytest

from src.retrieval.busca_saude_fisica import consulta_de_recomendacao


def _llm(sistema, usuario):
    return {"consulta": "acute ankle sprain interventions clinicians should"}


@pytest.mark.parametrize("pergunta, pede", [
    ("como tratar entorse de tornozelo?", True),
    ("o que fazer para dor lombar?", True),
    ("o que fazer quando se fica sem ar ao subir escadas?", False),
    ("como fazer stiff sem machucar a lombar?", False),
])
def test_so_em_pergunta_de_tratamento(pergunta, pede):
    assert bool(consulta_de_recomendacao(pergunta, _llm)) is pede


@pytest.mark.parametrize("llm", [None, lambda s, u: None, lambda s, u: {"consulta": ""}])
def test_sem_consulta_nada_muda(llm):
    assert consulta_de_recomendacao("como tratar entorse de tornozelo?", llm) == []
