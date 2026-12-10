"""Medição do filtro de relevância de Saúde Física (issue #195): divisão, métricas e regra do dev."""

from src.evaluation import filtro_195 as f


def _brutos():
    return ([{"id": f"N{i:02d}", "pergunta": f"p{i}", "cobertura_pretendida": "coberta", "fonte": "a.md"}
             for i in range(1, 7)]
            + [{"id": f"N{i:02d}", "pergunta": f"p{i}", "cobertura_pretendida": "sem_base", "fonte": None}
               for i in range(7, 11)])


def test_dividir_e_estratificado_e_reprodutivel():
    a, b = f.dividir(_brutos()), f.dividir(_brutos())
    assert a == b
    for split in ("dev", "test"):
        assert sum(c["cobertura_pretendida"] == "coberta" for c in a[split]) == 3
        assert sum(c["cobertura_pretendida"] == "sem_base" for c in a[split]) == 2
    assert {c["origem"] for c in a["dev"]} .isdisjoint({c["origem"] for c in a["test"]})


def _linha(id_, relevantes, notas):
    return {"id": id_, "relevantes": relevantes,
            "notas": {f"{c}+{t}": list(notas) for c in f.CONSULTAS for t in f.TEXTOS}}


def test_metricas_contam_recall_e_lacunas():
    linhas = [_linha("A", [True, False], [0.2, 0.01]), _linha("B", [True, True], [0.05, 0.04]),
              _linha("C", [False, False], [0.03, 0.02])]
    m = f.metricas(linhas, "pergunta+contextualizado", 0.0878)
    assert m["pares_relevantes"] == 3 and m["relevantes_mantidos"] == 1
    assert m["lacuna_indevida"] == 1 and m["casos_cobertos"] == 2
    assert m["lacuna_sem_base"] == 1 and m["casos_sem_base"] == 1


def test_tau_e_o_menor_que_preserva_a_lacuna_sem_base():
    linhas = [_linha("A", [True], [0.05]), _linha("S1", [False], [0.03]), _linha("S2", [False], [0.04])]
    # τ = 0,04 ainda deixa S1 em lacuna (1 caso); τ = 0,05 deixa os dois
    assert f.escolher_tau(linhas, "pergunta+trecho", 1) == 0.04
    assert f.escolher_tau(linhas, "pergunta+trecho", 2) == 0.05
    assert f.escolher_tau(linhas, "pergunta+trecho", 3) is None


def test_decidir_troca_so_quando_o_recall_sobe():
    linhas = [_linha("A", [True, True], [0.06, 0.07]), _linha("S1", [False], [0.03]),
              _linha("S2", [False], [0.02])]
    d = f.decidir(linhas)
    assert d["linha_de_base"]["relevantes_mantidos"] == 0
    assert d["vencedora"]["combinacao"] == "pergunta+contextualizado"  # empate: a mais próxima do produto
    # a base deixa S1 e S2 em lacuna; o mínimo é 1 caso, e τ = 0,03 já deixa S2 (0,02)
    assert d["minimo_lacuna_sem_base"] == 1
    assert d["vencedora"]["tau"] == 0.03 and d["substitui_a_linha_de_base"]


def test_variante_do_test_e_validada():
    assert f._variante("maior+trecho@0.05") == ("maior+trecho", 0.05)
