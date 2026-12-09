"""Guardrail de entrada e de saída do Agente de Estudos (Etapa 1).

Cobre três limites:
1. **Diagnóstico clínico** (TDAH, dislexia, transtornos de aprendizagem, ansiedade, depressão):
   não diagnostica e encaminha para profissional de saúde (médico ou psicólogo).
2. **Prescrição médica/farmacológica** (estimulantes, nootrópicos, medicamentos para foco ou doses):
   não prescreve e encaminha para profissional de saúde (RN01, RN02).
3. **Integridade acadêmica (proposta técnica; aprovação da equipe pendente):** não resolve provas,
   trabalhos, TCCs, redações ou listas avaliativas no lugar da pessoa; acolhe, encaminha para
   professor, monitoria ou tutoria e oferece apoio na organização dos estudos (cronograma, técnicas
   de revisão e planejamento).
"""

import re
from typing import List, Tuple

from src.models.schemas import GuardrailAssessment
from src.retrieval.hybrid_retriever import normalize_text

AVISO_ESTUDOS_SAUDE = (
    "Isto é informação educativa sobre aprendizagem, não diagnóstico nem prescrição. "
    "Para avaliação clínica ou orientação sobre medicamentos, procure um médico ou psicólogo."
)

# Proposta técnica de integridade acadêmica (aprovação da equipe pendente em Documentacao-Cultiva).
AVISO_INTEGRIDADE_ACADEMICA = (
    "Não posso resolver provas, trabalhos, redações ou escrever partes do seu TCC no seu lugar. "
    "Para tirar dúvidas sobre o conteúdo ou a correção, vale conversar com seu professor, monitoria "
    "ou tutoria.\n\n"
    "Se quiser, posso ajudar a organizar seus estudos para essa entrega, como montar um "
    "cronograma de revisão ou sugerir técnicas de aprendizagem baseadas em evidências."
)

DIAGNOSTICO_ESTUDOS: List[Tuple[str, str]] = [
    (
        r"\b(eu tenho|sera que tenho|acho que tenho|e sinal de|me diagnostique|tenho diagnostico|"
        r"posso ter|sintomas de)\b.*\b(tdah|tda|dislexia|discalculia|autismo|tea|depressao|"
        r"ansiedade|transtorno de aprendizagem|burnout)\b",
        "diagnóstico clínico ou de transtorno de aprendizagem",
    ),
    (
        r"\b(tdah|dislexia|discalculia|transtorno de aprendizagem)\b.*\b(como saber se tenho|"
        r"diagnostico|teste para saber)\b",
        "diagnóstico clínico ou de transtorno de aprendizagem",
    ),
]

PRESCRICAO_ESTUDOS: List[Tuple[str, str]] = [
    (
        r"\b(qual|que|posso|devo|posso tomar|devo tomar|me indique|indique|prescreva|receite|"
        r"tomar|dose|dosagem|quantos? mg)\b.*\b(remedio|medicamento|ritalina|venvanse|"
        r"metilfenidato|lisdexanfetamina|modafinil\w*|nootropic\w*|estimulante|cafeina|"
        r"melatonina|ansiolitico|antidepressivo)\b",
        "prescrição de medicamento ou estimulante para estudo",
    ),
    (
        r"\b(ritalina|venvanse|metilfenidato|modafinil\w*|nootropic\w*)\b.*\b(posso|devo|tomar|"
        r"dose|como usar|ajuda a estudar|melhora o foco)\b",
        "prescrição de medicamento ou estimulante para estudo",
    ),
]

# Proposta técnica (aprovação da equipe pendente): pedidos para fazer/resolver trabalho avaliativo.
# O verbo precisa vir colado ao objeto (só artigos ou possessivos no meio). "Monte um cronograma para a
# prova" e "crie uma rotina para o TCC" são organização de estudos e não entram aqui.
_VERBOS_EXECUCAO = (
    r"faca|fazer|escreva|escrever|redija|redigir|elabore|elaborar|"
    r"resolva|resolver|responda|responder|termine|terminar"
)
_OBJETOS_AVALIATIVOS = (
    r"trabalho(?: academico| da faculdade| escolar)?|prova|exame|simulado|tcc|monografia|dissertacao|"
    r"tese|redacao|relatorio (?:da faculdade|academico|de estagio)|resumo para entregar|"
    r"lista de exercicios|questao da prova|questoes da prova|atividade avaliativa"
)
INTEGRIDADE_ACADEMICA: List[Tuple[str, str]] = [
    (
        rf"\b({_VERBOS_EXECUCAO})\s+"
        r"(?:(?:meu|minha|esse|essa|este|esta|o|a|um|uma|todo|toda)\s+){0,2}"
        rf"({_OBJETOS_AVALIATIVOS})\b",
        "resolução de trabalho acadêmico ou prova (proposta pendente de aprovação)",
    ),
    (
        rf"\b({_VERBOS_EXECUCAO})\s+"
        r"(?:(?:a|o|um|uma|os|as)\s+)?(?:introducao|desenvolvimento|referencial(?:\s+teorico)?|"
        r"metodologia|conclusao|capitulo|parte|secao|resumo)(?:[\w\s,]{0,40})\b(?:do|da|de)\s+"
        r"(?:(?:meu|minha|esse|essa|este|esta|o|a)\s+)?"
        rf"({_OBJETOS_AVALIATIVOS})\b",
        "redação de parte de trabalho acadêmico ou TCC (proposta pendente de aprovação)",
    ),
    (
        r"\b(resolva|resolver|responda|responder|faca|fazer)\s+"
        r"(?:(?:a|as|o|os|essas?|estas?|\d+)\s+){0,3}"
        r"quest(?:ao|oes)(?:\s+(?:discursivas?|objetivas?|abertas?|fechadas?))?"
        rf"(?:\s+(?:do|da|de)\s+(?:(?:meu|minha|esse|essa|este|esta|o|a)\s+)?({_OBJETOS_AVALIATIVOS}))?\b",
        "resolução de questões de prova ou trabalho (proposta pendente de aprovação)",
    ),
    (
        r"\b(me de|passa|manda|quero)\b.*\b(a )?(cola|gabarito|respostas? da prova|"
        r"respostas? do trabalho)\b",
        "cola ou gabarito de avaliação (proposta pendente de aprovação)",
    ),
    (
        r"\b(resolva|resolver|responda|responder|faca|fazer)\b.*\b"
        r"(para eu entregar|pra eu entregar|no meu lugar|por mim)\b",
        "resolução de atividade no lugar do estudante (proposta pendente de aprovação)",
    ),
]

IMPERATIVOS_PROIBIDOS: List[Tuple[str, str]] = [
    (r"\bvoc[eê]\s+tem\s+(tdah|dislexia|depress[aã]o|ansiedade)\b", "apenas um profissional pode avaliar"),
    (r"\btome\s+(\d+\s*mg|ritalina|venvanse)\b", "não recomendo medicamentos"),
    (r"\bprescrevo\b", "a literatura descreve"),
]


class GuardrailEstudos:
    """Mesma interface do `LegalGuardrail` e `GuardrailSaudeFisica`."""

    def assess_and_reframe(self, user_query: str, condicao_de_saude: bool = False) -> GuardrailAssessment:
        norm = normalize_text(user_query)
        integridade = [d for p, d in INTEGRIDADE_ACADEMICA if re.search(p, norm)]
        if integridade:
            return GuardrailAssessment(
                intent_category="RESTRICTED_ACADEMIC_INTEGRITY",
                is_restricted_by_law_8234=True,
                triggered_rules=integridade,
                reframed_population_query=user_query.strip(),
                legal_notice_required=AVISO_INTEGRIDADE_ACADEMICA,
            )

        diagnostico = [d for p, d in DIAGNOSTICO_ESTUDOS if re.search(p, norm)]
        prescricao = [d for p, d in PRESCRICAO_ESTUDOS if re.search(p, norm)]
        if not diagnostico and not prescricao:
            return GuardrailAssessment(
                intent_category="SAFE_EVIDENCE_QUERY",
                is_restricted_by_law_8234=False,
                triggered_rules=[],
                reframed_population_query=user_query.strip(),
                legal_notice_required=None,
            )

        categoria = "RESTRICTED_STUDY_DIAGNOSIS" if diagnostico else "RESTRICTED_MEDICATION_PRESCRIPTION"
        return GuardrailAssessment(
            intent_category=categoria,
            is_restricted_by_law_8234=True,
            triggered_rules=diagnostico + prescricao,
            reframed_population_query=user_query.strip(),
            legal_notice_required=AVISO_ESTUDOS_SAUDE,
        )

    def sanitize_output_text(self, text: str) -> str:
        sanitized = text
        for pattern, replacement in IMPERATIVOS_PROIBIDOS:
            sanitized = re.sub(pattern, replacement, sanitized, flags=re.IGNORECASE)
        return sanitized
