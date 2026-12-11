"""Avaliação das combinações da busca de Saúde Física (issue #228): limiar aplicado depois e calibração."""

import pytest

from src.evaluation.busca_saude_fisica import CONDICOES, CUSTO, calibrar, entradas_da_busca, resultado_com_limiar
from src.retrieval.busca_saude_fisica import BuscaSaudeFisica, pergunta_da_busca

COBERTURA = {"A": {"cobertura": "coberto"}, "B": {"cobertura": "nao_coberto"}}
REGISTROS = [
    {"id": "A", "trechos": [{"chunk_id": "a1", "nota": 0.50}, {"chunk_id": "a2", "nota": 0.05}]},
    {"id": "B", "trechos": [{"chunk_id": "b1", "nota": 0.10}]},
]
JULGADOS = {"A|a1": "parcial", "A|a2": "sim", "B|b1": "nao"}


def test_chega_o_melhor_julgamento_entre_os_trechos_que_passam():
    baixo = resultado_com_limiar(REGISTROS, JULGADOS, COBERTURA, 0.02)
    assert baixo["chegou"] == {"sim": 1, "nao": 1}
    assert baixo["grupos"] == {"funciona": 1, "trecho_irrelevante": 1}
    alto = resultado_com_limiar(REGISTROS, JULGADOS, COBERTURA, 0.20)
    assert alto["chegou"] == {"parcial": 1, "lacuna": 1}
    assert alto["grupos"] == {"funciona": 1, "nao_sei_correto": 1}


def test_par_sem_julgamento_fica_de_fora_e_e_contado():
    r = resultado_com_limiar(REGISTROS, {"A|a1": "sim"}, COBERTURA, 0.02)
    assert r["sem_julgamento"] == 2


def test_calibracao_respeita_o_piso_do_nao_sei_e_prefere_o_limiar_mais_alto():
    # Com piso 1, só limiares acima de 0,10 mantêm o "não sei" em B; entre eles, todos dão funciona 1.
    assert calibrar(REGISTROS, JULGADOS, COBERTURA, piso_nao_sei=1) == 0.30
    assert calibrar(REGISTROS, JULGADOS, COBERTURA, piso_nao_sei=0) == 0.30


def test_condicoes_e_custo_cobrem_as_mesmas_seis():
    assert sorted(CONDICOES) == sorted(CUSTO) and len(CONDICOES) == 6
    assert not any(vars(CONDICOES["base"]).values())


CONSULTA = {"subpergunta": "Como ganhar massa sem treinar?", "pergunta_completa": "proteína sem treinar dá músculo?",
            "trecho_hipotetico": None, "ingles": ["muscle gain diet only"]}


def test_avaliacao_usa_a_subpergunta_quando_a_pergunta_e_de_mais_de_uma_area():
    busca = BuscaSaudeFisica(ingles=True, glossario=False)
    principal, extras, filtro = entradas_da_busca("proteína sem treinar dá músculo?",
                                                  {**CONSULTA, "varias_areas": True}, busca)
    assert principal == filtro == "Como ganhar massa sem treinar?"
    assert extras == ["muscle gain diet only"]


def test_consulta_gravada_sem_varias_areas_continua_com_a_frase_da_pessoa():
    principal, _, filtro = entradas_da_busca("dói o joelho", CONSULTA, BuscaSaudeFisica(glossario=False))
    assert principal == filtro == "dói o joelho"


@pytest.mark.parametrize("varias_areas,tem_historico,esperada", [
    (False, False, "frase"), (True, False, "sub"), (False, True, "sub")])
def test_consulta_principal_do_chat_e_da_avaliacao(varias_areas, tem_historico, esperada):
    assert pergunta_da_busca("frase", "sub", varias_areas, tem_historico) == esperada
