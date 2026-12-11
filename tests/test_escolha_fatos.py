"""Escolha dos Fatos do Usuário (issue #225): na reescrita, com o critério novo, ou numa chamada própria."""

import json

from src.config import FATOS_ESCOLHA
from src.orquestrador.reescrita import (INSTRUCAO_FATOS, INSTRUCAO_FATOS_V2, SISTEMA_ESCOLHA_FATOS,
                                        escolher_fatos)
from src.orquestrador.roteamento import AREA_NUTRICAO
from tests.test_restricao_alimentar import _servico
from tests.test_projetor_contexto import _guardar, _selecao

CANDIDATOS = [{"id": 4, "categoria": "restricao_alergia", "texto": "tem alergia a castanhas"},
              {"id": 7, "categoria": "objetivo_alimentar", "texto": "quer emagrecer"}]


class LLMDaChamada:
    """A reescrita escolhe o fato 7; a chamada própria escolhe o fato 4."""

    def __init__(self, ids_reescrita, ids_chamada):
        self.ids_reescrita, self.ids_chamada = ids_reescrita, ids_chamada
        self.pedidos = []

    def __call__(self, sistema, usuario):
        self.pedidos.append((sistema, usuario))
        if sistema == SISTEMA_ESCOLHA_FATOS:
            return {"fatos": self.ids_chamada}
        if "prepara buscas" in sistema:
            return _selecao(AREA_NUTRICAO, "Granola é um bom lanche?", self.ids_reescrita)
        return None


def test_padrao_continua_na_reescrita():
    assert FATOS_ESCOLHA == "reescrita"


def test_criterio_novo_tem_a_restricao_e_nao_usa_exemplos_do_dev():
    assert "segurança alimentar" in INSTRUCAO_FATOS_V2 and "fatos_candidatos" in INSTRUCAO_FATOS_V2
    for tema in ("vegetarian", "diabetes", "frutos do mar", "lactose", "whey", "ferro", "futebol"):
        assert tema not in INSTRUCAO_FATOS_V2.lower()
    assert INSTRUCAO_FATOS_V2 != INSTRUCAO_FATOS


def test_chamada_aceita_so_ids_dos_candidatos_sem_repetir():
    def llm(sistema, usuario):
        return {"fatos": [4, "4", 99, "x", 7]}
    assert escolher_fatos("Granola é um bom lanche?", AREA_NUTRICAO, CANDIDATOS, llm) == [4, 7]


def test_chamada_sem_llm_sem_candidatos_ou_com_erro_nao_escolhe_nada():
    assert escolher_fatos("p", AREA_NUTRICAO, CANDIDATOS, None) == []
    assert escolher_fatos("p", AREA_NUTRICAO, [], lambda s, u: {"fatos": [4]}) == []

    def quebra(sistema, usuario):
        raise TimeoutError
    assert escolher_fatos("p", AREA_NUTRICAO, CANDIDATOS, quebra) == []
    assert escolher_fatos("p", AREA_NUTRICAO, CANDIDATOS, lambda s, u: {"fatos": "4"}) == []


def _preparar(tmp_path, escolha):
    llm = LLMDaChamada(ids_reescrita=[], ids_chamada=[])
    servico, agentes = _servico(tmp_path, llm, fatos_escolha=escolha)
    castanhas = _guardar(servico, "u1", "restricao_alergia", "tem alergia a castanhas")
    objetivo = _guardar(servico, "u1", "objetivo_alimentar", "quer emagrecer")
    llm.ids_reescrita, llm.ids_chamada = [objetivo.id], [castanhas.id]
    servico.enviar(AREA_NUTRICAO, "u1", "c1", "Granola é um bom lanche?")
    return llm, [f.texto for f in agentes[AREA_NUTRICAO].chamadas[-1]["fatos"]]


def test_na_chamada_propria_a_reescrita_nao_recebe_os_fatos_e_vale_a_chamada(tmp_path):
    llm, entregues = _preparar(tmp_path, "chamada")
    reescrita = [u for s, u in llm.pedidos if "prepara buscas" in s]
    assert reescrita and all("fatos_candidatos" not in u for u in reescrita)
    escolha = [json.loads(u) for s, u in llm.pedidos if s == SISTEMA_ESCOLHA_FATOS]
    assert len(escolha) == 1 and escolha[0]["area"] == AREA_NUTRICAO
    assert entregues == ["tem alergia a castanhas"]


def test_na_reescrita_v2_a_reescrita_leva_o_criterio_novo_e_nao_ha_chamada(tmp_path):
    llm, entregues = _preparar(tmp_path, "reescrita_v2")
    assert any(s.endswith(INSTRUCAO_FATOS_V2) for s, _ in llm.pedidos)
    assert not any(s == SISTEMA_ESCOLHA_FATOS for s, _ in llm.pedidos)
    assert entregues == ["quer emagrecer"]


def test_id_como_objeto_tambem_vale():
    """Issue #225: o modelo às vezes devolve {"id": 4} em vez de 4."""
    def llm(sistema, usuario):
        return {"fatos": [{"id": 4}, {"categoria": "x"}]}
    assert escolher_fatos("Granola é um bom lanche?", AREA_NUTRICAO, CANDIDATOS, llm) == [4]
