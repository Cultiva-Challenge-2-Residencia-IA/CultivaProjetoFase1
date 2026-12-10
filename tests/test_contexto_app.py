"""Testes do esquema e da projeção do Contexto do App (issue #179)."""

import pytest
from pydantic import ValidationError

from src.api import MensagemDoChat
from src.config import CONTEXTO_MAX_ITENS, CONTEXTO_MAX_TEXTO
from src.orquestrador.contexto_app import ContextoDoApp, projetar_para_area
from src.orquestrador.roteamento import AREA_ESTUDOS, AREA_NUTRICAO, AREA_SAUDE_FISICA


def test_mensagem_do_chat_sem_contexto_continua_valida():
    pedido = MensagemDoChat(conversa_id="conv-1", mensagem="Qual a recomendação de fibras?")
    assert pedido.contexto is None


def test_contexto_valido_aceita_todas_as_partes_e_tom():
    contexto = ContextoDoApp(
        checkin={"humor": "bom", "energia": "alta", "estresse": "baixo", "agua": "1.5 L",
                 "atividade": "caminhada", "prioridade": "dormir cedo"},
        nutricao={"refeicoes": [{"id": "r1", "nome": "Café da manhã"}], "registros": ["aveia e banana"]},
        treino={"treino_ativo": "Força A", "progresso": "2 de 4"},
        estudos={"materias": ["Cálculo"], "tarefas_proximas": ["Lista 3"]},
        data_local="2026-12-08",
        tom="acolhedor",
    )
    pedido = MensagemDoChat(conversa_id="conv-1", mensagem="Oi", contexto=contexto)
    assert pedido.contexto is not None
    assert pedido.contexto.tom == "acolhedor"
    assert pedido.contexto.data_local == "2026-12-08"


def test_contexto_rejeita_tom_invalido_e_excesso_de_tamanho():
    with pytest.raises(ValidationError):
        ContextoDoApp(tom="formal")

    with pytest.raises(ValidationError):
        ContextoDoApp(checkin={"humor": "x" * (CONTEXTO_MAX_TEXTO + 1)})

    with pytest.raises(ValidationError):
        ContextoDoApp(nutricao={"registros": ["item"] * (CONTEXTO_MAX_ITENS + 1)})

    with pytest.raises(ValidationError):
        ContextoDoApp(estudos={"materias": ["y" * (CONTEXTO_MAX_TEXTO + 1)]})


def test_projetar_para_area_isola_areas_e_checkin():
    contexto = ContextoDoApp(
        checkin={"humor": "bem", "agua": "2 L", "atividade": "corrida", "prioridade": "foco"},
        nutricao={"refeicoes": [{"id": "r1", "nome": "Almoço"}], "registros": ["arroz e feijão"]},
        treino={"treino_ativo": "Corrida 5k", "progresso": "semana 2"},
        estudos={"materias": ["Física"], "tarefas_proximas": ["Resumo"]},
        tom="direto",
    )

    nutri, campos_nutri = projetar_para_area(contexto, AREA_NUTRICAO)
    assert "nutricao" in nutri
    assert "treino" not in nutri
    assert "estudos" not in nutri
    assert "tom" not in nutri
    assert nutri["checkin"] == {"humor": "bem", "agua": "2 L", "prioridade": "foco"}
    assert "atividade" not in nutri["checkin"]
    assert set(campos_nutri) == {"checkin.humor", "checkin.agua", "checkin.prioridade",
                                 "nutricao.refeicoes", "nutricao.registros"}

    fisica, campos_fisica = projetar_para_area(contexto, AREA_SAUDE_FISICA)
    assert "treino" in fisica
    assert "nutricao" not in fisica
    assert "estudos" not in fisica
    assert fisica["checkin"]["atividade"] == "corrida"
    assert "treino.treino_ativo" in campos_fisica

    estudos, campos_estudos = projetar_para_area(contexto, AREA_ESTUDOS)
    assert "estudos" in estudos
    assert "nutricao" not in estudos
    assert "treino" not in estudos
    assert estudos["checkin"] == {"humor": "bem", "prioridade": "foco"}
    assert set(campos_estudos) == {"checkin.humor", "checkin.prioridade",
                                   "estudos.materias", "estudos.tarefas_proximas"}
