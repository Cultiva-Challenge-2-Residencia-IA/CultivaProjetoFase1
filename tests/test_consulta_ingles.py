"""Consulta em inglês na busca de Saúde Física (issue #222): consultas extras por condição e chave do julgamento."""

from src.evaluation.consulta_ingles import CONDICOES, chave, condicoes, consultas_extras

CONSULTAS = {"trecho_hipotetico": "Walking 30 minutes a day reduces risk.",
             "reformulacoes": ["daily walking health benefits", "brisk walking adults", "step count mortality"]}


def test_cada_condicao_leva_suas_consultas_extras():
    assert consultas_extras("base", CONSULTAS) == []
    assert consultas_extras("hyde", CONSULTAS) == ["Walking 30 minutes a day reduces risk."]
    assert consultas_extras("ingles1", CONSULTAS) == ["daily walking health benefits"]
    assert len(consultas_extras("ingles3", CONSULTAS)) == 3
    assert consultas_extras("hyde", {}) == [] and consultas_extras("ingles1", {}) == []


def test_mesmos_trechos_em_outra_ordem_tem_a_mesma_chave():
    a = [{"chunk_id": "x-1"}, {"chunk_id": "y-2"}]
    assert chave("E001", a) == chave("E001", list(reversed(a)))
    assert chave("E001", a) != chave("E002", a)


def test_confirmacao_mede_so_a_base_e_a_condicao_escolhida():
    assert condicoes("dev") == CONDICOES
    assert condicoes("confirmacao") == ("base", "ingles1")
