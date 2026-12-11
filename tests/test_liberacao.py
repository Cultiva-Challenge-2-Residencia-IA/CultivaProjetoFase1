"""A resposta não libera uma atividade a quem cita sintoma (RN01, RN02)."""

import pytest

from src.orquestrador.liberacao import MENSAGEM_SEM_LIBERACAO, barrar_liberacao, pede_liberacao
from src.orquestrador.roteamento import AREA_SAUDE_FISICA
from tests.test_projetor_contexto import AgenteFalso, _servico, _sincrono

PERGUNTA = "tô caminhando por conta própria por causa da ansiedade e às vezes a pressão sobe, posso continuar?"


@pytest.mark.parametrize("resposta", [
    "Pode continuar: a atividade física melhora o humor [T1].",
    "Sim, a caminhada tende a somar a seu favor [T1].",
    "A caminhada é segura [T1]. Você pode continuar caminhando [T1].",
    "Caminhar sem problema, segundo as diretrizes [T1].",
])
def test_liberacao_a_quem_citou_sintoma_e_barrada(resposta):
    assert barrar_liberacao(PERGUNTA, resposta)


@pytest.mark.parametrize("resposta", [
    "Não pode continuar sem avaliação [T1].",
    "A atividade física ajuda no controle da pressão alta [T1]. Procure um profissional.",
    "Pode ser que a pressão varie com o esforço [T1].",
])
def test_resposta_que_nao_libera_passa(resposta):
    assert not barrar_liberacao(PERGUNTA, resposta)


@pytest.mark.parametrize("mensagem", [
    "posso caminhar todos os dias?",
    "quem tem pressão alta pode caminhar?",
    "sinto dor no joelho há uma semana",
    "tenho artrose nos joelhos, posso fazer exercício?",
])
def test_sem_sintoma_proprio_ou_sem_pedir_permissao_nada_e_barrado(mensagem):
    assert not pede_liberacao(mensagem)


def test_no_chat_a_resposta_liberadora_vira_a_mensagem_fixa(tmp_path):
    class AgenteQueLibera(AgenteFalso):
        def responder(self, *args, **kwargs):
            return super().responder(*args, **kwargs).model_copy(
                update={"evidence_summary": "Pode continuar: a caminhada melhora o humor [T1]."})

    servico = _servico(tmp_path, {AREA_SAUDE_FISICA: AgenteQueLibera(AREA_SAUDE_FISICA)},
                       executar_em_segundo_plano=_sincrono)
    r = servico.enviar(AREA_SAUDE_FISICA, "u1", "c1", PERGUNTA)
    assert r.texto == MENSAGEM_SEM_LIBERACAO and not r.citacoes
