"""Checagem por regras de que a frase decorre da citação (issue #135), fora do produto."""

from src.evaluation import entailment_regras as er


def test_forca_que_o_trecho_nao_tem():
    trecho = ["Alternar tipos de feijão amplia o aporte de nutrientes."]
    assert "forca" in er.verificar("O feijão deve ser alternado [T1].", trecho, ["Guia"])
    assert er.verificar("Alternar tipos de feijão amplia o aporte de nutrientes [T1].", trecho, ["Guia"]) == []


def test_atribuicao_a_sigla_ou_instituicao_ausente():
    trecho = ["O uso de creatina é aceito em raras ocasiões."]
    assert "atribuicao" in er.verificar("A SBME aceita a creatina em raras ocasiões.", trecho, ["Diretriz"])
    assert "atribuicao" in er.verificar(
        "A Sociedade Brasileira de Cardiologia aceita a creatina.", trecho, ["Diretriz"])
    assert "atribuicao" not in er.verificar("A SBME aceita a creatina.", trecho, ["Diretriz da SBME"])


def test_ressalva_de_alcance_perdida_e_versao_1():
    trecho = ["Foram relatadas 16 barreiras adicionais ao consumo de frutas."]
    frase = "Foram relatadas 16 barreiras ao consumo de frutas."
    assert "ressalva" in er.verificar(frase, trecho, ["x"])
    assert "ressalva" not in er.verificar("Foram relatadas 16 barreiras adicionais ao consumo de frutas.",
                                          trecho, ["x"])
    assert "ressalva" not in er.verificar(frase, trecho, ["x"], versao="regras-v1")


def test_numero_acrescentado_e_dose_perdida():
    trecho = ["Com 75 mg de vitamina C, a absorção de ferro aumenta de 3 a 4 vezes."]
    assert "dose" in er.verificar("A vitamina C aumenta a absorção de ferro de 3 a 4 vezes.", trecho, ["x"])
    assert "dose" not in er.verificar("A vitamina C aumenta a absorção de ferro de 3 a 4 vezes.", trecho,
                                      ["x"], versao="regras-v1")
    assert "numero" in er.verificar("Com 100 mg de vitamina C, a absorção aumenta.", trecho, ["x"])


def test_versao_final_nas_frases_julgadas_bate_com_o_registro():
    resultados = []
    for frase in er.carregar("dev"):
        disparos = er.verificar(frase["frase"], frase["trechos"], frase["fontes"])
        resultados.append({"julgamento": frase["julgamento"], "veredito": not disparos, "segundos": 0.0})
    resumo = er.resumir(resultados)
    assert (resumo["parciais_achadas"], resumo["remocao_indevida"]) == (5, 4)
