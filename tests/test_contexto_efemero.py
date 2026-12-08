"""Testes do Projetor de contexto efêmero para o Contexto do App (issue #179)."""

import logging
import sqlite3

from src.chat.fatos import FatosSQLite
from src.chat.historico import HistoricoSQLite
from src.chat.servico import ServicoDeChat
from src.models.schemas import ConsultantResponse
from src.orquestrador.contexto_app import ContextoDoApp
from src.orquestrador.roteamento import AREA_NUTRICAO, AREA_SAUDE_FISICA


class _AgenteEspiao:
    def __init__(self, area: str) -> None:
        self.area = area
        self.recebidos = []

    def responder(self, pergunta, top_k, consultas_extras, historico, fatos=(), contexto_app=None):
        self.recebidos.append(contexto_app)
        return ConsultantResponse(
            response_id=f"r-{self.area}",
            original_query=pergunta,
            effective_query=pergunta,
            intent_category="educativa",
            evidence_grade="alta",
            evidence_summary=f"Resposta {self.area} [T1].",
            physiological_mechanism="",
            protocol_findings="",
            practical_recommendations=[],
            guardrail_triggered=False,
            fundamentacao_status="llm_citacoes_validas",
            limitations="",
            retrieved_chunks=[],
            prompt_version="test",
            corpus_version="test",
            model_version="test",
            fontes_version="test",
        )


def test_projetor_isola_contexto_por_area_e_nao_persiste(tmp_path, caplog):
    db_path = tmp_path / "chat.sqlite3"
    nutri = _AgenteEspiao(AREA_NUTRICAO)
    fisica = _AgenteEspiao(AREA_SAUDE_FISICA)
    servico = ServicoDeChat(
        agentes={AREA_NUTRICAO: nutri, AREA_SAUDE_FISICA: fisica},
        historico=HistoricoSQLite(db_path),
        fatos=FatosSQLite(db_path),
        reescrita_com_llm=False,
    )
    contexto = ContextoDoApp(
        checkin={"humor": "segredo-humor-xyz", "agua": "segredo-agua-xyz", "atividade": "segredo-treino-xyz"},
        nutricao={"registros": ["segredo-prato-xyz"]},
        treino={"treino_ativo": "segredo-supino-xyz"},
        estudos={"materias": ["segredo-calculo-xyz"]},
    )

    with caplog.at_level(logging.DEBUG):
        resposta = servico.enviar(
            "geral", "u1", "c1",
            "Como conciliar alimentação e treino hoje?",
            contexto=contexto,
        )

    assert len(nutri.recebidos) == 1
    assert "nutricao" in nutri.recebidos[0]
    assert "treino" not in nutri.recebidos[0]
    assert "estudos" not in nutri.recebidos[0]
    assert "atividade" not in nutri.recebidos[0]["checkin"]

    assert len(fisica.recebidos) == 1
    assert "treino" in fisica.recebidos[0]
    assert "nutricao" not in fisica.recebidos[0]
    assert "estudos" not in fisica.recebidos[0]

    # Apenas os nomes dos campos ficam registrados na resposta.
    assert set(resposta.contexto_campos_entregues[AREA_NUTRICAO]) == {
        "checkin.humor", "checkin.agua", "nutricao.registros"
    }
    assert set(resposta.contexto_campos_entregues[AREA_SAUDE_FISICA]) == {
        "checkin.humor", "checkin.agua", "checkin.atividade", "treino.treino_ativo"
    }

    # Nenhum valor do contexto pode aparecer nos logs ou no SQLite.
    for segredo in ("segredo-humor-xyz", "segredo-agua-xyz", "segredo-treino-xyz",
                    "segredo-prato-xyz", "segredo-supino-xyz", "segredo-calculo-xyz"):
        assert segredo not in caplog.text

    with sqlite3.connect(db_path) as con:
        tabelas = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        for tabela in tabelas:
            linhas = con.execute(f"SELECT * FROM {tabela}").fetchall()
            texto_tabela = repr(linhas)
            assert "segredo-" not in texto_tabela


def test_formatar_contexto_e_citacao_com_contexto():
    from src.orquestrador.contexto_app import formatar_contexto_para_prompt
    from src.rag.verificador.citacoes import verificar_citacoes

    texto = formatar_contexto_para_prompt({"checkin": {"agua": "2 L"}, "nutricao": {"registros": ["aveia"]}})
    assert "[Registro do Usuário no App] checkin.agua: 2 L" in texto
    assert "[Registro do Usuário no App] nutricao.registros: aveia" in texto

    # [CONTEXTO] junto de [T1] é válido quando tem_contexto=True; sozinho, reprova (RN04).
    ok = verificar_citacoes(
        {"evidence_summary": "A aveia fornece fibras solúveis [T1][CONTEXTO].",
         "physiological_mechanism": "", "protocol_findings": ""},
        n_trechos=1, tem_contexto=True,
    )
    assert ok.valida

    so_contexto = verificar_citacoes(
        {"evidence_summary": "Você registrou aveia hoje [CONTEXTO].",
         "physiological_mechanism": "", "protocol_findings": ""},
        n_trechos=1, tem_contexto=True,
    )
    assert not so_contexto.valida
    assert so_contexto.frases_so_contexto


def test_redigir_com_tom_muda_texto_e_preserva_citacoes():
    import json
    from src.orquestrador.redator import redigir

    chamadas = []

    def llm_falso(sistema, usuario_json):
        dados = json.loads(usuario_json)
        chamadas.append(dados)
        tom = dados.get("tom", "")
        if "direto" in tom:
            return {"frases": [{"frase": "Fibras ajudam na saciedade.", "origem": [1]}]}
        if "acolhedor" in tom:
            return {"frases": [{"frase": "Que bom cuidar disso: fibras ajudam na saciedade.", "origem": [1]}]}
        return {"frases": [{"frase": "As fibras contribuem para a saciedade.", "origem": [1]}]}

    base = "As fibras auxiliam na saciedade [T1][CONTEXTO]."
    sem_tom = redigir("Fibras ajudam?", base, llm_falso)
    direto = redigir("Fibras ajudam?", base, llm_falso, tom="direto")
    acolhedor = redigir("Fibras ajudam?", base, llm_falso, tom="acolhedor")

    assert "tom" not in chamadas[0]
    assert direto != acolhedor
    assert "[T1][CONTEXTO]" in direto
    assert "[T1][CONTEXTO]" in acolhedor
    assert "[T1][CONTEXTO]" in sem_tom
