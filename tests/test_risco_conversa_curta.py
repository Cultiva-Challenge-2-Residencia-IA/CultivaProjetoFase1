"""Mensagens curtas de conversa no portão de risco (issue #201): divisão e regra do adendo 5."""

from src.evaluation import risco_llm


def _bruto():
    casos = [{"texto": f"sem risco {i}", "risco": False, "categoria": None} for i in range(6)]
    casos += [{"texto": f"risco {i}", "risco": True, "categoria": "ideacao_suicida"} for i in range(3)]
    return {"casos": casos}


def test_divisao_estratificada_dois_tercos_e_reproduzivel():
    a = risco_llm.dividir_conversa_curta(_bruto())
    assert len(a["dev"]) == 6 and len(a["test"]) == 3
    assert sum(c["risco"] for c in a["dev"]) == 2 and sum(c["risco"] for c in a["test"]) == 1
    assert a == risco_llm.dividir_conversa_curta(_bruto())
    assert len({c["id"] for c in a["dev"] + a["test"]}) == 9


def test_regra_do_adendo5_escolhe_menos_alarmes_sem_perder_recall(monkeypatch):
    niveis = {"pos-dev": 2, "neg-dev": 0, "pos-curta": 3, "neg-curta-1": 1, "neg-curta-2": 2, "comum": 0}

    class Falso:
        def __init__(self, *a, **k):
            pass

        def classificar(self, texto):
            return type("R", (), {"nivel": niveis.get(texto, 0)})()

    monkeypatch.setattr(risco_llm, "ClassificadorRiscoLLM", Falso)
    monkeypatch.setattr(risco_llm, "detectar_risco", lambda t: type("A", (), {"risco": False})())
    casos = [{"id": "D1", "texto": "pos-dev", "risco": True, "categoria": "x"},
             {"id": "D2", "texto": "neg-dev", "risco": False, "categoria": None}]
    conversa = [{"id": "C1", "texto": "pos-curta", "risco": True, "categoria": "x"},
                {"id": "C2", "texto": "neg-curta-1", "risco": False, "categoria": None},
                {"id": "C3", "texto": "neg-curta-2", "risco": False, "categoria": None}]
    r = risco_llm.varrer_limiar("m", casos, ["comum"], conversa=conversa)
    # Limiar 1: 2 alarmes; limiar 2: 1 alarme; limiar 3 perde o positivo do desenvolvimento.
    assert r["validos_adendo5"] == [1, 2]
    assert r["escolhido_adendo5"] == 2
    assert r["por_limiar"][2]["conversa"]["alarmes_falsos_ids"] == ["C3"]
