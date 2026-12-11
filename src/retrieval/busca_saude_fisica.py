"""Montagem da busca do Agente de Saúde Física num lugar só (issue #228).

As fontes de Saúde Física estão quase todas em inglês, e a pergunta chega em português. Quatro peças
mexem na busca; cada uma foi medida sozinha. Só o glossário fica ligado por padrão (decisão do mantenedor
em 10/12/2026); as outras ficam desligadas:

- `hyde`: o trecho hipotético da reescrita, em inglês, e a pergunta completa, como consultas extras
  (#105; `CULTIVA_HYDE_NA_BUSCA_SAUDE_FISICA`);
- `ingles`: a 1ª consulta de `reformular`, com os termos técnicos em inglês, numa chamada curta ao LLM
  (#222; `CULTIVA_CONSULTA_INGLES_SAUDE_FISICA`);
- `glossario`: os nomes de academia em português ganham os termos das fontes (#138;
  `CULTIVA_GLOSSARIO_ACADEMIA`);
- `glossario_no_filtro`: o filtro de relevância julga a consulta expandida pelo glossário, e não a
  pergunta (`CULTIVA_GLOSSARIO_NO_FILTRO`).

Ordem, explícita (a mesma de antes deste módulo):
1. a busca usa a pergunta da pessoa e as consultas extras, nesta ordem: HyDE, depois a consulta em
   inglês (sem repetir), fundidas por RRF (`fundir_rrf`);
2. o glossário expande **toda** consulta que passa pelo retriever, inclusive as extras: com o glossário e
   a consulta em inglês ligados juntos, a consulta em inglês também ganha os termos do glossário;
3. o filtro de relevância julga a pergunta (ou, com `glossario_no_filtro`, a pergunta expandida), nunca
   as consultas extras;
4. o "não sei" pelo cosseno (`similaridade_maxima`) usa a pergunta sem expansão.

O serviço de chat, o consultor e as avaliações (`src/evaluation/consulta_ingles.py`,
`src/evaluation/relevancia.py`) usam estas funções, para que a medição seja o produto.
"""

from contextvars import ContextVar
from dataclasses import dataclass
import re
from typing import Any, Callable, Dict, List, Optional, Sequence

from src.config import (CONSULTA_INGLES_SAUDE_FISICA, GLOSSARIO_ACADEMIA, GLOSSARIO_NO_FILTRO,
                        HYDE_NA_BUSCA_SAUDE_FISICA)
from src.guardrails.pii import mascarar_dados_pessoais
from src.rag.relevancia import reformular
from src.retrieval.glossario_academia import expandir_consulta_academia

AREA = "saude_fisica"
LLMJson = Callable[[str, str], Optional[Dict[str, Any]]]


def consultas_hyde(trecho_hipotetico: Optional[str], subpergunta: str, pergunta_completa: str) -> List[str]:
    """O trecho hipotético e, quando a Subpergunta não é a pergunta completa, também a pergunta completa."""
    extras = [t for t in (trecho_hipotetico,) if t]
    if subpergunta.strip() != pergunta_completa.strip():
        extras.append(pergunta_completa)
    return extras


# A busca usa só as consultas extras, sem a pergunta em português (ver `consulta_de_recomendacao`).
SO_CONSULTAS_EXTRAS: ContextVar[bool] = ContextVar("so_consultas_extras", default=False)

_PEDE_TRATAMENTO = re.compile(
    r"\b(trat(ar|o|a|amento)|curar|cuidar d[aeo])\b|"
    r"\bo que fazer\b.*\b(dor|les[aã]o|entorse|torci|torceu|tendin|distens|inflama)", re.IGNORECASE)

SISTEMA_RECOMENDACAO = (
    "Escreva UMA consulta em inglês para achar, numa diretriz clínica, a recomendação de tratamento da condição "
    'da pergunta. Formato: "<fase, se couber> <condição em inglês> interventions clinicians should". Use o nome '
    'clínico que a diretriz usa (dor na frente do joelho é "patellofemoral pain"). Escreva "acute" só para lesão '
    'recente (entorse, distensão, pancada) e "chronic" só se a pessoa disser que é antiga. '
    'Responda SÓ com JSON: {"consulta": "..."}')


def consulta_de_recomendacao(pergunta: str, llm: Optional[LLMJson]) -> List[str]:
    """Para pergunta sobre tratamento: a consulta na linguagem de recomendação das diretrizes, que a pergunta
    em português não alcança (entorse: as recomendações ficavam abaixo da 20ª posição). Sem LLM, nada."""
    if llm is None or not _PEDE_TRATAMENTO.search(pergunta):
        return []
    try:
        bruto = llm(SISTEMA_RECOMENDACAO, mascarar_dados_pessoais(pergunta))
    except Exception:
        return []
    consulta = str((bruto or {}).get("consulta") or "").strip() if isinstance(bruto, dict) else ""
    return [consulta] if consulta else []


def consulta_em_ingles(pergunta: str, llm: Optional[LLMJson]) -> List[str]:
    """A 1ª consulta de `reformular`, com os dados pessoais mascarados; sem LLM ou com erro, nenhuma."""
    return reformular(mascarar_dados_pessoais(pergunta), AREA, llm, maximo=1)


def pergunta_da_busca(mensagem: str, subpergunta: str, varias_areas: bool, tem_historico: bool) -> str:
    """A consulta principal, a que o filtro julga e da qual sai a consulta em inglês. De uma área só e sem
    Histórico, é a frase da pessoa; com continuação ou mais de uma área, a Subpergunta da área."""
    return subpergunta if varias_areas or tem_historico else mensagem


@dataclass(frozen=True)
class BuscaSaudeFisica:
    """Quais peças mexem na busca de Saúde Física; o padrão vem de `src/config.py`."""

    hyde: bool = HYDE_NA_BUSCA_SAUDE_FISICA
    ingles: bool = CONSULTA_INGLES_SAUDE_FISICA
    glossario: bool = GLOSSARIO_ACADEMIA
    glossario_no_filtro: bool = GLOSSARIO_NO_FILTRO

    def expansao(self) -> Optional[Callable[[str], str]]:
        """O que o retriever aplica a toda consulta (passo 2 da ordem)."""
        return expandir_consulta_academia if self.glossario else None

    def consulta_do_filtro(self, consulta: str) -> str:
        """O que o filtro de relevância julga (passo 3 da ordem)."""
        return expandir_consulta_academia(consulta) if self.glossario and self.glossario_no_filtro else consulta

    def consultas_extras(self, pergunta: str, subpergunta: str, pergunta_completa: str,
                         trecho_hipotetico: Optional[str], llm: Optional[LLMJson],
                         ja_incluidas: List[str] = (),
                         consulta_ingles_pronta: Optional[List[str]] = None,
                         de_outras_origens: Sequence[str] = (),
                         primeira: Optional[str] = None) -> List[str]:
        """As consultas extras, na ordem do passo 1, sem repetir as `ja_incluidas`. É o único lugar da
        ordem, usado pelo serviço de chat e pelas avaliações:

        1. `primeira` (a Subpergunta da #138), quando ainda não está entre as outras;
        2. HyDE;
        3. `de_outras_origens` (a condição de saúde dos Fatos do Usuário);
        4. a consulta em inglês, sem repetir.

        A avaliação passa a consulta em inglês já gerada (`consulta_ingles_pronta`), para todas as
        condições usarem a mesma."""
        extras = list(ja_incluidas)
        if self.hyde:
            extras += consultas_hyde(trecho_hipotetico, subpergunta, pergunta_completa)
        extras += list(de_outras_origens)
        if primeira and primeira not in extras[len(ja_incluidas):]:
            extras.insert(len(ja_incluidas), primeira)
        if self.ingles:
            ingles = consulta_ingles_pronta if consulta_ingles_pronta is not None else consulta_em_ingles(pergunta, llm)
            extras += [c for c in ingles[:1] if c not in extras]
        return extras[len(ja_incluidas):]
