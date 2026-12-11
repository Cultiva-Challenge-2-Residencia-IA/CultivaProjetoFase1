"""Exploração com perguntas da internet (eval/exploracao/criterios.md): grupos e áreas."""

from src.evaluation.exploracao import areas_da_pergunta, grupo


def test_grupos_cruzam_cobertura_e_o_que_chegou():
    assert grupo("coberto", "sim") == "funciona"
    assert grupo("parcial", "parcial") == "funciona"
    assert grupo("coberto", "nao") == "erro_de_busca"
    assert grupo("coberto", "lacuna") == "erro_de_busca"
    assert grupo("nao_coberto", "lacuna") == "nao_sei_correto"
    assert grupo("nao_coberto", "nao") == "trecho_irrelevante"
    assert grupo("nao_coberto", "sim") == "cobertura_subestimada"


def test_sem_termo_de_area_vale_a_area_provavel_da_coleta():
    assert areas_da_pergunta({"pergunta": "isso faz mal?", "area_provavel": "saude_fisica"}) == ["saude_fisica"]
    assert areas_da_pergunta({"pergunta": "isso faz mal?", "area_provavel": "as_duas"}) == ["nutricao", "saude_fisica"]
    assert areas_da_pergunta({"pergunta": "isso faz mal?", "area_provavel": "fora"}) == []
