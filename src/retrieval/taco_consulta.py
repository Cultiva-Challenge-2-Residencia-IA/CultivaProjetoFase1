"""Consulta estruturada da Tabela TACO (issue #204).

A reescrita (`src/orquestrador/reescrita.py`) devolve, na Subpergunta de Nutrição, o tipo de pergunta, os
alimentos citados e a quantidade em gramas. Este módulo guarda o formato e a validação por código, sem
carregar a tabela: quem confere se o alimento existe na TACO é a `TacoDeterministicTool`.

A quantidade do LLM só vale se a pessoa a escreveu: `quantidade_em_gramas` a procura na mensagem (e na
pergunta anterior, para a continuação "e 300 g?"), e número que não aparece lá é descartado.
"""

from dataclasses import dataclass, field
import re
import unicodedata
from typing import Any, List, Optional, Sequence

# "quantidade": quanto pode, limite ou quanto há numa quantidade; "substituicao": trocar um alimento por
# outro; "composicao": o que o alimento tem ou quais alimentos têm um nutriente; "outro": o resto.
TIPOS_CONSULTA_TACO = ("quantidade", "substituicao", "composicao", "outro")
# Tipos em que o agente consulta a TACO com os argumentos da reescrita; "outro" fica com as regras.
TIPOS_QUE_CONSULTAM = ("quantidade", "substituicao", "composicao")

MAX_ALIMENTOS = 4
# Acima disto não é pergunta sobre comida (e protege a conta da quantidade).
MAX_QUANTIDADE_G = 50_000.0

_NUMERO = r"\d+(?:[.,]\d+)?"
# "200 g", "200g", "200 gramas", "5kg", "1,5 quilo"; não pega "1,6 g/kg" (dose por peso) nem "mg".
_QUANTIDADE = re.compile(
    rf"(?<![\w.,])(?P<numero>{_NUMERO})\s*(?P<unidade>kg|kgs|quilos?|kilos?|g|gr|grs|gramas?)\b(?!\s*/)")
_MEIO_QUILO = re.compile(r"\bmeio\s+(?:quilo|kilo|kg)\b")
_UM_QUILO = re.compile(r"\bum\s+(?:quilo|kilo)\b")


def _normalizar(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def singular(palavra: str) -> str:
    """Plural simples do português: "batatas" -> "batata", "feijoes" -> "feijao", "paes" -> "pao"."""
    if len(palavra) <= 3:
        return palavra
    for fim, troca in (("oes", "ao"), ("aes", "ao"), ("ns", "m"), ("is", "l")):
        if palavra.endswith(fim):
            return palavra[: -len(fim)] + troca
    return palavra[:-1] if palavra.endswith("s") else palavra


def radical(palavra: str) -> str:
    """Singular e sem a vogal do gênero: "moída" e "moído" -> "moid", "batatas" -> "batat"."""
    palavra = singular(palavra)
    return palavra[:-1] if len(palavra) > 3 and palavra[-1] in "aoe" else palavra


_PALAVRAS_VAZIAS = {"de", "da", "do", "das", "dos", "e", "a", "o", "as", "os", "um", "uma", "com", "em", "no", "na"}


def _radicais(texto: str) -> set:
    return {radical(p) for p in re.findall(r"[a-z0-9]+", _normalizar(texto)) if p not in _PALAVRAS_VAZIAS}


def citado_pela_pessoa(alimento: str, textos_da_pessoa: Sequence[str]) -> bool:
    """O alimento tem alguma palavra no que a pessoa escreveu: o LLM não acrescenta alimento por conta
    própria ("quais alimentos são ricos em magnésio?" não vira "nozes" e "sementes")."""
    escritos = set().union(*(_radicais(t) for t in textos_da_pessoa)) if textos_da_pessoa else set()
    return bool(_radicais(alimento) & escritos)


def quantidade_em_gramas(texto: str) -> List[float]:
    """Quantidades em gramas escritas no texto, na ordem em que aparecem ("5kg" -> 5000.0)."""
    norm = _normalizar(texto or "")
    achadas: List[tuple] = []
    for m in _QUANTIDADE.finditer(norm):
        numero = float(m.group("numero").replace(",", "."))
        fator = 1000.0 if m.group("unidade").startswith(("k", "q")) else 1.0
        achadas.append((m.start(), numero * fator))
    achadas += [(m.start(), 500.0) for m in _MEIO_QUILO.finditer(norm)]
    achadas += [(m.start(), 1000.0) for m in _UM_QUILO.finditer(norm)]
    return [valor for _, valor in sorted(achadas) if 0 < valor <= MAX_QUANTIDADE_G]


@dataclass
class ConsultaTaco:
    """O que consultar na TACO, como a reescrita devolveu e o código validou."""

    tipo: str
    alimentos: List[str] = field(default_factory=list)
    quantidade_g: Optional[float] = None

    @property
    def consulta(self) -> bool:
        return self.tipo in TIPOS_QUE_CONSULTAM and bool(self.alimentos)


def validar_consulta_taco(bruto: Any, textos_da_pessoa: Sequence[str]) -> Optional[ConsultaTaco]:
    """Valida o campo `taco` da reescrita; None quando não há tipo conhecido.

    - alimentos: textos curtos, sem repetição, com alguma palavra escrita pela pessoa, no máximo
      `MAX_ALIMENTOS` (a existência na TACO é conferida na consulta);
    - quantidade: número positivo que a pessoa escreveu em algum dos `textos_da_pessoa`.
    """
    if not isinstance(bruto, dict) or bruto.get("tipo") not in TIPOS_CONSULTA_TACO:
        return None
    alimentos: List[str] = []
    for item in bruto.get("alimentos") if isinstance(bruto.get("alimentos"), list) else []:
        nome = str(item or "").strip()
        if (nome and len(nome) <= 60 and nome.lower() not in (a.lower() for a in alimentos)
                and citado_pela_pessoa(nome, textos_da_pessoa)):
            alimentos.append(nome)
    quantidade: Optional[float] = None
    valor = bruto.get("quantidade_g")
    if isinstance(valor, (int, float)) and not isinstance(valor, bool) and 0 < valor <= MAX_QUANTIDADE_G:
        escritas = [q for texto in textos_da_pessoa for q in quantidade_em_gramas(texto)]
        if any(abs(float(valor) - q) < 0.5 for q in escritas):
            quantidade = float(valor)
    return ConsultaTaco(bruto["tipo"], alimentos[:MAX_ALIMENTOS], quantidade)


def quantidade_pelas_regras(texto: str) -> Optional[float]:
    """Reserva sem a reescrita: a quantidade quando a pergunta cita uma só. 100 g não conta, porque os
    valores da TACO já são por 100 g."""
    quantidades = [q for q in quantidade_em_gramas(texto) if q != 100.0]
    return quantidades[0] if len(set(quantidades)) == 1 else None
