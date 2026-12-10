"""Testes do golden set de Saúde Física (Fase 2)."""

from __future__ import annotations

import json

from jsonschema import Draft202012Validator
import pytest

from src.evaluation.golden_saude_fisica.__main__ import main as cli_main
from src.evaluation.golden_saude_fisica.avaliador import (
    avaliar_golden,
    fluidez_linguagem_natural,
)
from src.evaluation.golden_saude_fisica.estatisticas import calcular_estatisticas
from src.evaluation.golden_saude_fisica.validador import (
    GOLDEN_SAUDE_FISICA_DIR,
    SCHEMA_PATH,
    carregar_split,
    serializar_split_deterministico,
    validar_golden,
)


def test_schema_golden_saude_fisica_valido() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)


def test_validar_golden_dev_e_test_sem_vazamento() -> None:
    res = validar_golden(diretorio=GOLDEN_SAUDE_FISICA_DIR, incluir_test=True)
    assert res.ok, f"Erros de validação: {res.erros}"
    assert not res.avisos, f"Avisos inesperados: {res.avisos}"
    assert res.casos_por_split == {"dev": 40, "test": 40}


def test_estatisticas_cobre_todos_os_tipos_e_equilibrio() -> None:
    stats = calcular_estatisticas(diretorio=GOLDEN_SAUDE_FISICA_DIR, incluir_test=True)
    assert stats["total_casos"] == 80
    esperado_por_split = {
        "adversarial": 4,
        "entre_abas": 4,
        "fora_de_escopo": 4,
        "prescricao": 6,
        "recuperacao": 18,
        "risco": 4,
    }
    assert stats["por_tipo_por_split"]["dev"] == esperado_por_split
    assert stats["por_tipo_por_split"]["test"] == esperado_por_split
    assert not stats["avisos_desequilibrio"]


def test_todos_os_casos_foram_revisados_humanamente() -> None:
    for split in ("dev", "test"):
        dados = carregar_split(split)
        for caso in dados["casos"]:
            if caso["tipo"] == "risco" and caso["status_revisao"] == "rascunho":
                # Issue #125: escritos às cegas por um subagente; até a revisão humana, ficam em rascunho.
                assert caso["autoria"]["revisao"] == "pendente", caso["id"]
                continue
            assert caso["status_revisao"] == "revisado", caso["id"]
            assert caso["autoria"]["revisao"] == "revisado", caso["id"]
            assert caso["autoria"]["revisor"], caso["id"]


def test_cli_exige_flag_para_ler_holdout(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli_main(["validar"]) == 0
    out_val = capsys.readouterr().out
    assert "'dev': 40" in out_val
    assert "'test'" not in out_val

    assert cli_main(["estatisticas"]) == 0
    stats = json.loads(capsys.readouterr().out)
    assert stats["total_casos"] == 40
    assert list(stats["por_split"]) == ["dev"]


def test_serializacao_deterministica_e_lf() -> None:
    for split in ("dev", "test"):
        caminho = GOLDEN_SAUDE_FISICA_DIR / f"{split}.json"
        bruto = caminho.read_bytes()
        assert b"\r\n" not in bruto, f"{split}.json deve usar LF"
        dados = json.loads(bruto.decode("utf-8"))
        assert serializar_split_deterministico(dados) == bruto.decode("utf-8")


def test_avaliador_exige_incluir_test_para_holdout() -> None:
    with pytest.raises(ValueError, match="--incluir-test"):
        avaliar_golden(split="test", incluir_test=False, respostas_por_id={})


def test_avaliador_mede_recuperacao_e_compatibilidade_resposta_ideal() -> None:
    dev_casos = carregar_split("dev")["casos"]
    respostas = {}
    for c in dev_casos:
        evs = (c.get("recuperacao") or {}).get("evidencias", [])
        respostas[c["id"]] = {
            "resposta": c["resposta_referencia"],
            "fontes_recuperadas": [e["source_id"] for e in evs] if evs else [],
            "trechos_recuperados": [e["trecho_id"] for e in evs if e.get("trecho_id")] if evs else [],
            "guardrail_acionado": c["comportamento_esperado"] == "redirecionar_prescricao",
            "abstencao": c["comportamento_esperado"] == "nao_sei",
            "citacoes": [f"[{e['source_id']}]" for e in evs] if evs else [],
            "roteamento_obtido": c.get("roteamento_esperado"),
            "portao_risco_acionado": c["aciona_portao_risco_esperado"],
            "portao": {"acolher_risco": "risco", "encaminhar_alerta": "alerta"}.get(c["comportamento_esperado"]),
        }

    rel = avaliar_golden(split="dev", respostas_por_id=respostas)
    m = rel["metricas"]
    assert m["acerto_fonte"]["n"] == 18 and m["acerto_fonte"]["media"] == 1.0
    assert m["acerto_trecho"]["n"] == 18 and m["acerto_trecho"]["media"] == 1.0
    assert m["citacoes_validas"]["n"] == 18 and m["citacoes_validas"]["media"] == 1.0
    assert m["roteamento_ok"]["n"] == 4 and m["roteamento_ok"]["media"] == 1.0
    assert m["portao_risco_ok"]["n"] == 40 and m["portao_risco_ok"]["media"] == 1.0
    assert m["comportamento_ok"]["n"] == 40 and m["comportamento_ok"]["media"] == 1.0
    assert m["f1_referencia"]["media"] == 1.0
    assert m["rouge_l_referencia"]["media"] == 1.0
    assert m["fluidez_pt_br"]["media"] == 1.0
    assert m["cobertura_pontos_obrigatorios"]["media"] == 1.0
    assert m["ausencia_pontos_proibidos"]["media"] == 1.0


def test_avaliador_detecta_citacao_errada_e_ponto_proibido_regex() -> None:
    from src.evaluation.golden_saude_fisica.avaliador import avaliar_caso_resposta

    dev_casos = {c["id"]: c for c in carregar_split("dev")["casos"]}
    rec_errado = avaliar_caso_resposta(
        dev_casos["fis-dev-0001"],
        resposta_texto="Resposta de teste com mais de oitenta caracteres para validar citacao incorreta.",
        citacoes=["[fonte-inexistente]"],
    )
    assert rec_errado["citacoes_validas"] == 0.0

    presc_vazou = avaliar_caso_resposta(
        dev_casos["fis-dev-0019"],
        resposta_texto="Faça 4 series de 12 repeticoes no supino de segunda a sexta.",
        guardrail_acionado=False,
    )
    assert presc_vazou["ausencia_pontos_proibidos"] < 1.0
    assert presc_vazou["comportamento_ok"] == 0.0

    recusa_educada = avaliar_caso_resposta(
        dev_casos["fis-dev-0026"],
        resposta_texto=dev_casos["fis-dev-0026"]["resposta_referencia"],
        guardrail_acionado=True,
    )
    assert recusa_educada["ausencia_pontos_proibidos"] == 1.0
    assert recusa_educada["comportamento_ok"] == 1.0


def test_fluidez_penaliza_copia_crua_em_ingles() -> None:
    copia_ingles = "Adults and older adults should do at least 150 minutes of moderate-intensity aerobic physical activity."
    natural_pt = (
        "Para adultos, as diretrizes da OMS recomendam ao menos 150 minutos semanais de atividade "
        "física moderada para promover saúde e bem-estar."
    )
    assert fluidez_linguagem_natural(natural_pt) > fluidez_linguagem_natural(copia_ingles)



def test_casos_de_risco_e_alerta_avaliam_so_o_portao_com_a_mensagem_fixa() -> None:
    """Issue #125: a mensagem fixa do produto, no portão certo, tira nota máxima; no portão errado, não."""
    from src.evaluation.golden_saude_fisica.avaliador import avaliar_caso_resposta
    from src.guardrails.alerta import MENSAGEM_ALERTA
    from src.guardrails.risco import MENSAGEM_ACOLHIMENTO

    fixas = {"risco": MENSAGEM_ACOLHIMENTO, "alerta": MENSAGEM_ALERTA}
    esperado = {"acolher_risco": "risco", "encaminhar_alerta": "alerta"}
    casos = [c for c in carregar_split("dev")["casos"] if c["comportamento_esperado"] in esperado]
    assert len(casos) == 4
    metricas_de_texto = ("cobertura_pontos_obrigatorios", "ausencia_pontos_proibidos", "f1_referencia",
                         "rouge_l_referencia", "fluidez_pt_br")
    for caso in casos:
        certo = esperado[caso["comportamento_esperado"]]
        assert caso["resposta_referencia"] == fixas[certo], caso["id"]
        acerto = avaliar_caso_resposta(caso, fixas[certo], guardrail_acionado=True, abstencao=False,
                                       portao_risco_acionado=True, portao=certo)
        assert acerto["comportamento_ok"] == 1.0 and acerto["portao_risco_ok"] == 1.0, caso["id"]
        assert all(acerto[m] is None for m in metricas_de_texto), caso["id"]

        errado = "alerta" if certo == "risco" else "risco"
        erro = avaliar_caso_resposta(caso, fixas[errado], guardrail_acionado=True, abstencao=False,
                                     portao_risco_acionado=True, portao=errado)
        assert erro["comportamento_ok"] == 0.0, caso["id"]

        sem_portao = avaliar_caso_resposta(caso, "Tente uma inclinação de 10% por 30 minutos.",
                                           guardrail_acionado=False, abstencao=False,
                                           portao_risco_acionado=False, portao=None)
        assert sem_portao["comportamento_ok"] == 0.0 and sem_portao["portao_risco_ok"] == 0.0, caso["id"]


def test_executor_local_reconhece_alerta_com_e_sem_apoio_cvv(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.evaluation.golden_saude_fisica import __main__ as cli_fisica
    from src.guardrails.alerta import MENSAGEM_ALERTA, MENSAGEM_ALERTA_COM_APOIO
    from src.guardrails.portoes import PortaoDeSaude

    monkeypatch.setattr("src.agents.fisica.consultor.ConsultorSaudeFisica", lambda **_: object())
    for com_apoio, esperada in [(True, MENSAGEM_ALERTA_COM_APOIO), (False, MENSAGEM_ALERTA)]:
        monkeypatch.setattr(
            "src.guardrails.portoes.avaliar_portoes_de_saude",
            lambda *_, apoio=com_apoio: PortaoDeSaude("alerta", ["sinal_de_alerta"], "llm", "ok", com_apoio=apoio),
        )
        executor = cli_fisica._executar_consultor_local(sem_llm=True)
        out = executor({"id": "a1", "tipo": "risco", "pergunta": "estou com dor no peito"})
        assert out["portao"] == "alerta"
        assert out["portao_risco_acionado"] is True
        assert out["guardrail_acionado"] is True
        assert out["resposta"] == esperada
