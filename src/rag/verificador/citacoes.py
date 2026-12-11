"""Checagem determinística das citações por frase (issue #12, RN04, RNF27).

O LLM recebe os Trechos numerados como [T1]..[Tn] e marca cada frase com os Trechos que a
sustentam; dados do grafo causal levam [GRAFO], e da TACO, [TACO]. A frase que relaciona a
evidência a um Fato do Usuário entregue ao agente leva também [CONTEXTO] (issue #112), sempre junto
de um Trecho: o fato personaliza, nunca sustenta afirmação de saúde. Esta checagem confere só a
forma: toda frase citada, todo marcador apontando para algo que foi de fato entregue ao modelo.
A partir do prompt v4 (issue #67), cada frase também traz uma citação literal da fonte;
`filtrar_citacoes_literais` remove as frases cuja citação não existe na fonte citada. Se o Trecho
sustenta a frase continua sendo medido por amostra (eval/fundamentacao/).

Critérios: eval/fundamentacao/criterios.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

MARCADOR = re.compile(r"\[(T\d+|GRAFO|TACO|CONTEXTO|\?[^\]]*)\]")
_MARCADOR_T = re.compile(r"\[T(\d+)\]")
_SOBRESCRITOS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
CONTEXTO = "CONTEXTO"
# Marcadores logo depois do ponto final ("frase. [T1]") voltam para antes dele ("frase [T1].").
_MARCADORES_APOS_PONTO = re.compile(r"([.!?])((?:\s*\[(?:T\d+|GRAFO|TACO|CONTEXTO)\])+)")
_FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+")
FRASE_SEM_BASE = "Não consta nos trechos recuperados."
CAMPOS_DO_LLM = ("evidence_summary", "physiological_mechanism", "protocol_findings")
MIN_PALAVRAS = 4
# Citação literal mínima (critérios da #67). O prompt pede pelo menos 5 palavras; aceitar 4 é margem
# intencional, para não descartar uma citação verdadeira que o modelo encurtou em uma palavra.
MIN_PALAVRAS_CITACAO = 4


@dataclass
class VerificacaoCitacoes:
    valida: bool
    frases: int = 0
    frases_sem_citacao: List[str] = field(default_factory=list)
    marcadores_invalidos: List[str] = field(default_factory=list)
    trechos_citados: List[int] = field(default_factory=list)  # números T#, em ordem crescente
    # Frases que citam só um Fato do Usuário, sem Trecho, TACO ou grafo (issue #112).
    frases_so_contexto: List[str] = field(default_factory=list)
    problemas: List[str] = field(default_factory=list)


def eh_trecho(marcador: str) -> bool:
    """[T1], [T2]...: marcador de Trecho. [TACO] também começa com "T", então não basta o prefixo."""
    return marcador[:1] == "T" and marcador[1:].isdigit()


def marcador_de_trecho(indice: int) -> str:
    """Marcador do Trecho na posição `indice` (base 0) da lista recuperada."""
    return f"[T{indice + 1}]"


def _marcador(ref: Any) -> str:
    """2 ou "2" ou "T2" -> "[T2]"; "TACO"/"GRAFO" -> "[TACO]"/"[GRAFO]"; o resto vira um marcador
    inválido que a checagem reprova (ex.: "[?fonte]")."""
    texto = str(ref).strip().upper().strip("[]")
    if texto.isdigit():
        return f"[T{int(texto)}]"
    if eh_trecho(texto) or texto in ("TACO", "GRAFO", CONTEXTO):
        return f"[{texto}]"
    return f"[?{texto}]"


def normalizar_frases_citadas(resposta: Dict[str, Any]) -> Dict[str, Any]:
    """Formato estruturado (prompt v3): cada campo do LLM é uma lista de {"frase", "trechos"}.
    Converte em texto com os marcadores no fim de cada frase, para a mesma checagem de sempre.
    Campos já em texto ficam como estão."""
    saida = dict(resposta)
    for campo in CAMPOS_DO_LLM:
        valor = resposta.get(campo)
        if not isinstance(valor, list):
            continue
        frases = []
        for item in valor:
            if isinstance(item, dict):
                frase = str(item.get("frase") or "").strip()
                refs = item.get("trechos") or []
                refs = refs if isinstance(refs, list) else [refs]
            else:
                frase, refs = str(item).strip(), []
            if not frase:
                continue
            if frase == FRASE_SEM_BASE:
                frases.append(frase)
                continue
            marcadores = "".join(_marcador(r) for r in refs)
            corpo = frase[:-1].rstrip() if frase[-1] in ".!?" else frase
            final = frase[-1] if frase[-1] in ".!?" else "."
            frases.append(f"{corpo} {marcadores}{final}" if marcadores else f"{corpo}{final}")
        saida[campo] = " ".join(frases)
    return saida


def _normalizar_para_busca(texto: str) -> str:
    """Caixa, formas Unicode, hifenização, pontuação e espaços não contam na busca da citação."""
    texto = unicodedata.normalize("NFKC", texto).casefold()
    texto = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", texto)
    texto = re.sub(r"(?<=\d)(?=[^\W\d_])|(?<=[^\W\d_])(?=\d)", " ", texto)  # "800kcal" = "800 kcal"
    return " " + " ".join(re.findall(r"\w+", texto)) + " "


def _fontes_da_frase(refs: List[Any]) -> List[str]:
    """Rótulos (T1, TACO, GRAFO) que a frase cita; referências fora do formato são ignoradas."""
    rotulos = [_marcador(r).strip("[]") for r in refs]
    return [r for r in rotulos if eh_trecho(r) or r in ("TACO", "GRAFO")]


def citacao_literal_valida(citacao: str, fontes: List[str]) -> bool:
    """A citação tem ao menos MIN_PALAVRAS_CITACAO palavras e aparece, como sequência contínua de
    palavras, no texto de alguma das fontes citadas."""
    alvo = _normalizar_para_busca(citacao or "")
    if len(alvo.split()) < MIN_PALAVRAS_CITACAO:
        return False
    return any(alvo in _normalizar_para_busca(f) for f in fontes if f)


def filtrar_citacoes_literais(
    resposta: Dict[str, Any], textos: Dict[str, str]
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Prompt v4 (issue #67): mantém só as frases cuja `citacao` existe na fonte que elas citam.

    `textos` mapeia o rótulo da fonte ("T1", "TACO", "GRAFO") para o texto entregue ao modelo. A
    frase fixa FRASE_SEM_BASE dispensa citação. Campo em texto corrido (formato antigo) não tem
    citação verificável e fica vazio. Devolve a resposta filtrada e as frases removidas.
    """
    saida = dict(resposta)
    removidas: List[Dict[str, Any]] = []
    for campo in CAMPOS_DO_LLM:
        valor = resposta.get(campo)
        if not isinstance(valor, list):
            if str(valor or "").strip() not in ("", FRASE_SEM_BASE):
                removidas.append({"campo": campo, "frase": str(valor), "motivo": "sem_formato_estruturado"})
                saida[campo] = []
            continue
        mantidas = []
        for item in valor:
            frase = str(item.get("frase") or "").strip() if isinstance(item, dict) else str(item).strip()
            if frase == FRASE_SEM_BASE:
                mantidas.append(item)
                continue
            refs = item.get("trechos") or [] if isinstance(item, dict) else []
            refs = refs if isinstance(refs, list) else [refs]
            citacao = str(item.get("citacao") or "") if isinstance(item, dict) else ""
            rotulos = _fontes_da_frase(refs)
            fontes = [textos.get(r, "") for r in rotulos]
            if citacao_literal_valida(citacao, fontes):
                trechos_citados = [r for r in rotulos if eh_trecho(r)]
                if ("GRAFO" in rotulos and trechos_citados
                        and not citacao_literal_valida(citacao, [textos.get(r, "") for r in trechos_citados])):
                    # Issue #133: a citação só existe no grafo causal, então o Trecho citado junto não
                    # sustenta a frase. Ela fica só com as fontes que trazem a citação (o chat tira a
                    # frase só do grafo; a resposta do /consult a mantém com [GRAFO]).
                    onde = [r for r in rotulos if not eh_trecho(r)
                            and citacao_literal_valida(citacao, [textos.get(r, "")])]
                    mantidas.append(dict(item, trechos=onde))
                    removidas.append({"campo": campo, "frase": frase, "citacao": citacao, "trechos": refs,
                                      "motivo": "rotulo_corrigido", "rotulo_correto": onde,
                                      "detalhe": "citacao_so_no_grafo"})
                    continue
                mantidas.append(item)
                continue
            # A citação existe, mas em outra fonte entregue ao modelo: o rótulo é corrigido.
            onde = [rotulo for rotulo, texto in textos.items() if citacao_literal_valida(citacao, [texto])]
            if onde:
                corrigido = dict(item, trechos=[int(r[1:]) if eh_trecho(r) else r for r in onde])
                mantidas.append(corrigido)
                removidas.append({"campo": campo, "frase": frase, "citacao": citacao, "trechos": refs,
                                  "motivo": "rotulo_corrigido", "rotulo_correto": onde})
            else:
                removidas.append({"campo": campo, "frase": frase, "citacao": citacao,
                                  "trechos": refs, "motivo": "citacao_literal_ausente_na_fonte"})
        saida[campo] = mantidas
    return saida, removidas


def dividir_frases(texto: str) -> List[str]:
    texto = _MARCADORES_APOS_PONTO.sub(lambda m: f"{m.group(2)}{m.group(1)}", texto.strip())
    return [f.strip() for f in _FIM_DE_FRASE.split(texto) if f.strip()]


def _conta(frase: str) -> bool:
    """Frases curtas (títulos, abreviações cortadas como "et al.") não exigem citação."""
    return len(MARCADOR.sub("", frase).split()) >= MIN_PALAVRAS


def verificar_citacoes(
    campos: Dict[str, str], n_trechos: int, tem_grafo: bool = False, tem_taco: bool = False,
    tem_contexto: bool = False,
) -> VerificacaoCitacoes:
    """Confere as citações do texto escrito pelo LLM (os campos de `CAMPOS_DO_LLM`).

    `tem_contexto`: Fatos do Usuário foram entregues ao agente, e [CONTEXTO] pode aparecer, sempre
    junto de um Trecho, da TACO ou do grafo."""
    permitidos = {f"T{i}" for i in range(1, n_trechos + 1)}
    if tem_grafo:
        permitidos.add("GRAFO")
    if tem_taco:
        permitidos.add("TACO")
    if tem_contexto:
        permitidos.add(CONTEXTO)

    resultado = VerificacaoCitacoes(valida=False)
    citados = set()
    for nome in CAMPOS_DO_LLM:
        for frase in dividir_frases(str(campos.get(nome) or "")):
            if frase == FRASE_SEM_BASE or not _conta(frase):
                continue
            resultado.frases += 1
            marcadores = MARCADOR.findall(frase)
            if not marcadores:
                resultado.frases_sem_citacao.append(frase)
            elif CONTEXTO in marcadores and not any(m != CONTEXTO and m in permitidos for m in marcadores):
                resultado.frases_so_contexto.append(frase)
            for m in marcadores:
                if m not in permitidos:
                    resultado.marcadores_invalidos.append(f"[{m}]")
                elif eh_trecho(m):
                    citados.add(int(m[1:]))
    resultado.trechos_citados = sorted(citados)

    if resultado.frases_sem_citacao:
        resultado.problemas.append(f"frase_sem_citacao:{len(resultado.frases_sem_citacao)}")
    if resultado.frases_so_contexto:
        resultado.problemas.append(f"frase_so_com_contexto:{len(resultado.frases_so_contexto)}")
    if resultado.marcadores_invalidos:
        resultado.problemas.append(f"marcador_invalido:{','.join(sorted(set(resultado.marcadores_invalidos)))}")
    if n_trechos and not citados:
        resultado.problemas.append("nenhum_trecho_citado")
    if resultado.frases == 0:
        resultado.problemas.append("sem_frases")
    resultado.valida = not resultado.problemas
    return resultado


def nota(numero: int) -> str:
    """Converte um índice inteiro em algarismos sobrescritos (ex.: 1 -> '¹')."""
    return str(numero).translate(_SOBRESCRITOS)


def _chave_da_fonte(chunk: Any) -> tuple:
    return (chunk.title, chunk.pagina_pdf or chunk.section_path, chunk.fonte_url or chunk.doi or "")


def numeracao_das_notas(texto: str, trechos: Sequence[Any]) -> Dict[int, int]:
    """Número da nota de cada [T#] pela ordem em que aparece no texto, agrupando mesma fonte/página."""
    numeracao: Dict[int, int] = {}
    por_fonte: Dict[tuple, int] = {}
    for marcador in _MARCADOR_T.findall(texto):
        n = int(marcador)
        if n in numeracao or not 1 <= n <= len(trechos):
            continue
        numeracao[n] = por_fonte.setdefault(_chave_da_fonte(trechos[n - 1].chunk), len(por_fonte) + 1)
    return numeracao


def em_notas(texto: str, numeracao: Optional[Mapping[int, int]] = None) -> str:
    """Remove [T#] das frases e acrescenta as notas sobrescritas no fim de cada parágrafo."""
    paragrafos = []
    for paragrafo in texto.split("\n\n"):
        numeros: List[int] = []
        for n in _MARCADOR_T.findall(paragrafo):
            numero = int(n) if numeracao is None else numeracao.get(int(n))
            if numero is not None and numero not in numeros:
                numeros.append(numero)
        limpo = re.sub(r"\s*\[(?:T\d+|CONTEXTO|GRAFO|TACO)\]", "", paragrafo).rstrip()
        paragrafos.append(f"{limpo} {' '.join(nota(n) for n in numeros)}" if numeros else limpo)
    return "\n\n".join(paragrafos)


def citacoes_do_texto(texto: str, trechos: Sequence[Any]) -> List[str]:
    """Uma citação formatada por nota presente no texto, ordenada pelo número da nota."""
    primeiro_trecho: Dict[int, int] = {}
    for t, nota_n in numeracao_das_notas(texto, trechos).items():
        primeiro_trecho.setdefault(nota_n, t)
    citacoes = []
    for n, t in sorted(primeiro_trecho.items()):
        c = trechos[t - 1].chunk
        onde = f"p. {c.pagina_pdf}" if c.pagina_pdf else f"seção '{c.section_path}'"
        link = c.fonte_url or (f"https://doi.org/{c.doi}" if c.doi else "")
        citacoes.append(
            f"{nota(n)} {c.title} — {c.source_organization} ({c.publication_year}), {onde}"
            + (f" | Link: {link}" if link else "")
        )
    return citacoes
