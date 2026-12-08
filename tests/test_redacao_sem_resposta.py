"""Redação quando as frases não respondem à pergunta (issue #203): o caso do salmão do teste manual de
08/12/2026, em que a resposta falou de ômega-3 na gestação e não disse nada sobre quantidade."""

from src.orquestrador.redator import AVISO_SEM_RESPOSTA_DIRETA, SISTEMA_REDACAO, SISTEMA_REDACAO_SEM_AVISO, redigir
from src.orquestrador.roteamento import AREA_NUTRICAO, AREA_SAUDE_FISICA
from tests.test_redacao import AgenteFalso, LLMFalso, _servico

TEXTO = ("O salmão é fonte de ômega-3 [T1]. O ômega-3 pode reduzir o parto prematuro [T1]. "
         "O Guia recomenda preferir peixes a carnes processadas [T2].")


def _llm(resposta):
    return lambda sistema, usuario: resposta


def _sem_resposta(*frases):
    return {"responde_a_pergunta": False, "frases": [{"frase": f, "origem": o} for f, o in frases]}


def test_sem_resposta_direta_comeca_pelo_aviso_fixo_e_mantem_os_marcadores():
    texto = redigir("Posso comer 5kg de salmão?", TEXTO, _llm(_sem_resposta(
        ("O que se sabe é que o salmão é fonte de ômega-3.", [1]))))
    assert texto.startswith(AVISO_SEM_RESPOSTA_DIRETA)
    assert "O que se sabe é que o salmão é fonte de ômega-3 [T1]." in texto


def test_sem_resposta_direta_leva_no_maximo_duas_frases():
    texto = redigir("Posso comer 5kg de salmão?", TEXTO, _llm(_sem_resposta(
        ("O salmão é fonte de ômega-3.", [1]), ("O ômega-3 pode reduzir o parto prematuro.", [2]),
        ("O Guia recomenda preferir peixes.", [3]))))
    assert texto.count("[T") == 2 and "preferir peixes" not in texto


def test_sem_o_campo_vale_como_resposta_direta():
    texto = redigir("Salmão faz bem?", TEXTO, _llm({"frases": [{"frase": "Faz: é fonte de ômega-3.", "origem": [1]}]}))
    assert texto == "Faz: é fonte de ômega-3 [T1]."


def test_campo_que_nao_e_booleano_reprova_a_redacao():
    resposta = {"responde_a_pergunta": "talvez", "frases": [{"frase": "O salmão tem ômega-3.", "origem": [1]}]}
    assert redigir("Posso comer 5kg de salmão?", TEXTO, _llm(resposta)) is None


def test_no_chat_a_resposta_sem_resposta_direta_indica_o_profissional_da_area(tmp_path):
    agentes = {AREA_NUTRICAO: AgenteFalso(AREA_NUTRICAO), AREA_SAUDE_FISICA: AgenteFalso(AREA_SAUDE_FISICA)}
    llm = LLMFalso(redacao=_sem_resposta(("O que se sabe é que alimentos ultraprocessados devem ser evitados.", [1])))
    r = _servico(tmp_path, agentes, llm).enviar(AREA_NUTRICAO, "u1", "c1", "Posso comer 5kg de salmão?")
    assert r.redacao == "aceita"
    assert r.texto.startswith(AVISO_SEM_RESPOSTA_DIRETA)
    assert r.texto.rstrip().endswith("procure um nutricionista.")


def test_prompt_nao_manda_mais_falar_do_tema_quando_nao_responde():
    assert "o que se sabe sobre o tema" not in SISTEMA_REDACAO
    assert "responde_a_pergunta" in SISTEMA_REDACAO


def test_com_a_flag_desligada_volta_o_prompt_e_o_comportamento_de_antes():
    # CULTIVA_REDACAO_AVISO_SEM_RESPOSTA=false: o prompt anterior à #203 e o campo ignorado.
    assert "o que se sabe sobre o tema" in SISTEMA_REDACAO_SEM_AVISO
    assert "responde_a_pergunta" not in SISTEMA_REDACAO_SEM_AVISO
    texto = redigir("Posso comer 5kg de salmão?", TEXTO, _llm(_sem_resposta(
        ("O salmão é fonte de ômega-3.", [1]))), com_aviso=False)
    assert texto == "O salmão é fonte de ômega-3 [T1]."
