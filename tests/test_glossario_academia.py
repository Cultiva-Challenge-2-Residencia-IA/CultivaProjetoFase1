"""Glossário de academia na busca de Saúde Física (issue #138, camada 1)."""

import pytest

from src.agents.fisica.consultor import ConsultorSaudeFisica
from src.models.schemas import DocumentChunk
from src.orquestrador.roteamento import AREA_NUTRICAO, AREA_SAUDE_FISICA, rotear_por_regras
from src.retrieval.glossario_academia import expandir_consulta_academia, termos_do_glossario
from src.retrieval.hybrid_retriever import HybridRetriever


def _chunk(i: int, texto: str) -> DocumentChunk:
    return DocumentChunk(chunk_id=f"fonte-{i}-p001-01", doc_id=f"fonte-{i}", title=f"Fonte {i}",
                         source_organization="Org", publication_year=2020, clinical_domain="x",
                         evidence_level="GUIDELINE_CONSENSUS", section_path="S", raw_text=texto,
                         contextualized_text=texto, pagina_pdf=1)


@pytest.mark.parametrize("pergunta,termo", [
    # Lista da issue: exercícios e máquinas
    ("supino reto ou inclinado?", "bench press"),
    ("supino inclinado com halter", "incline bench press"),
    ("supino na máquina vale?", "chest press machine"),
    ("voador ou crucifixo?", "pec deck fly"),
    ("crossover pra peito", "cable crossover"),
    ("puxada alta pega as costas?", "lat pulldown"),
    ("remada baixa", "seated row"),
    ("remada curvada", "bent over row"),
    ("serrote com halter", "one-arm dumbbell row"),
    ("quantas barra fixa por dia", "pull-up"),
    ("desenvolvimento de ombros sentado", "shoulder press overhead press"),
    ("desenvolvimento com halter", "shoulder press overhead press"),  # bug achado na medição (#138)
    ("elevação lateral até onde?", "lateral raise"),
    ("elevação frontal", "front raise"),
    ("crucifixo inverso", "reverse fly"),
    ("rosca direta", "biceps curl"),
    ("rosca martelo", "hammer curl"),
    ("rosca scott", "preacher curl"),
    ("tríceps na polia", "triceps pushdown"),
    ("tríceps testa", "skull crusher lying triceps extension"),
    ("agachamento livre", "squat"),
    ("agachamento hack", "hack squat"),
    ("agachamento búlgaro", "bulgarian split squat"),
    ("afundo ou avanço?", "lunge"),
    ("leg press 45", "leg press"),
    ("cadeira extensora", "leg extension"),
    ("cadeira flexora", "seated leg curl"),
    ("mesa flexora", "lying leg curl"),
    ("levantamento terra romeno", "romanian deadlift"),
    ("posso fazer stiff?", "stiff-leg deadlift romanian deadlift"),
    ("levantamento terra", "deadlift"),
    ("terra sumô", "sumo deadlift"),
    ("elevação pélvica", "hip thrust"),
    ("não quero fazer cadeira abdutora", "hip abduction machine"),
    ("cadeira adutora", "hip adduction machine"),
    ("glúteo na polia", "cable kickback glute"),
    ("elevação de panturrilha", "calf raise"),
    ("panturrilha em pé", "standing calf raise"),
    ("panturrilha sentado", "seated calf raise"),
    ("burrinho", "donkey calf raise"),
    ("abdominal tradicional", "crunch abdominal exercise"),
    ("prancha quanto tempo?", "plank"),
    # Equipamentos
    ("halteres ou barra?", "dumbbell"),
    ("barra W", "ez bar"),
    ("anilhas", "weight plates"),
    ("máquina smith", "smith machine"),
    ("máquina de polias", "cable machine"),
    ("gaiola de agachamento", "power rack"),
    ("banco ajustável", "adjustable bench"),
    ("esteira ou bicicleta ergométrica?", "treadmill"),
    ("bicicleta ergométrica", "stationary bike cycle ergometer"),
    ("simulador de escada", "stair climber"),
    # Terminologia de treino
    ("quantas séries?", "sets"),
    ("quantas repetições?", "repetitions"),
    ("tempo de descanso", "rest interval rest time"),
    ("grupo muscular", "muscle group"),
    ("músculo-alvo", "target muscle"),
    ("volume de treino", "training volume"),
    ("sobrecarga progressiva", "progressive overload"),
    ("amplitude de movimento", "range of motion"),
    ("treinar até a falha", "muscle failure proximity to failure"),
    ("exercício multiarticular", "compound multi-joint exercise"),
    ("exercício isolado", "isolation single-joint exercise"),
    ("divisão de treino", "workout split training split"),
])
def test_cada_termo_da_lista_ganha_o_termo_das_fontes(pergunta, termo):
    assert termo in termos_do_glossario(pergunta)


@pytest.mark.parametrize("pergunta", [
    "Caminhar na semana passada ajudou?",          # "passada" não é o afundo
    "Atividade física no desenvolvimento motor das crianças",  # "desenvolvimento" sozinho
    "Dor abdominal depois de correr",               # "abdominal" sozinho
    "O que é sedentarismo?",
])
def test_termos_ambiguos_ou_sem_academia_nao_expandem(pergunta):
    assert termos_do_glossario(pergunta) == []
    assert expandir_consulta_academia(pergunta) == pergunta


def test_expansao_acrescenta_sem_repetir_e_mantem_a_frase():
    pergunta = "não quero fazer cadeira abdutora, posso fazer stiff?"
    expandida = expandir_consulta_academia(pergunta)
    assert expandida.startswith(pergunta)
    assert expandida.count("hip abduction machine") == 1
    assert "romanian deadlift" in expandida


CHUNKS = [
    _chunk(1, "Romanian deadlift and stiff-leg deadlift for hamstring hypertrophy."),
    _chunk(2, "Physical activity guidelines for children aged one to two years."),
    _chunk(3, "Rotator cuff tendinopathy and shoulder pain management."),
]


def test_a_busca_usa_a_consulta_expandida():
    """Com o glossário, a pergunta em português acha o Trecho em inglês pelo BM25."""
    sem = HybridRetriever(CHUNKS, use_vector_store=False, vector_mode="legacy_lsa")
    com = HybridRetriever(CHUNKS, use_vector_store=False, vector_mode="legacy_lsa",
                          expansao_consulta=expandir_consulta_academia)
    pergunta = "posso fazer stiff no lugar da cadeira abdutora?"
    assert com.retrieve(pergunta, top_k=1)[0].chunk.doc_id == "fonte-1"
    assert sem.tokenized_corpus == com.tokenized_corpus  # os Trechos não mudam


def test_glossario_so_no_agente_de_saude_fisica_e_pela_chave():
    ligado = ConsultorSaudeFisica(chunks=CHUNKS, enable_ollama=False, reranker_na_busca=False,
                                  filtro_relevancia=False, glossario_academia=True)
    desligado = ConsultorSaudeFisica(chunks=CHUNKS, enable_ollama=False, reranker_na_busca=False,
                                     filtro_relevancia=False, glossario_academia=False)
    assert ligado.retriever.expansao_consulta is expandir_consulta_academia
    assert desligado.retriever.expansao_consulta is None


@pytest.mark.parametrize("mensagem", [
    "Quantas séries de agachamento?",
    "3 séries de 10 no supino",
    "faço séries até a falha",
    "Séries e repetições para iniciantes",
    "vale usar a máquina smith?",
    "crossover ou voador pro peito?",
    "sobrecarga progressiva funciona?",
])
def test_termos_de_academia_da_lista_vao_para_saude_fisica(mensagem):
    assert AREA_SAUDE_FISICA in rotear_por_regras(mensagem).areas


@pytest.mark.parametrize("mensagem", [
    "Assisti duas séries de TV hoje",
    "séries de TV ajudam a dormir?",
    "duas séries na netflix por dia atrapalham o sono?",
    "Uma série de estudos mostra que fibra ajuda?",   # revisão do PR #151
    "Ultraprocessados têm uma série de aditivos?",
])
def test_series_de_tv_nao_vao_para_saude_fisica(mensagem):
    """"Séries" é também série de TV e "uma série de": só conta com quantidade ou complemento de treino."""
    assert AREA_SAUDE_FISICA not in rotear_por_regras(mensagem).areas


def test_area_de_nutricao_nao_muda_com_o_glossario():
    assert rotear_por_regras("Whey depois do supino?").areas == [AREA_NUTRICAO, AREA_SAUDE_FISICA]
