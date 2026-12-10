"""Sincronizador (RF-IA09, issue #99): cruza as respostas dos Agentes de área numa só.

O LLM recebe a pergunta, as respostas já citadas de cada agente e os Trechos que elas citam,
renumerados num só intervalo ([T1]..[Tn]). Ele escreve a resposta única no mesmo formato da
citação por frase (prompt v4), e a mesma checagem confere: cada frase precisa de uma citação
copiada de um Trecho entregue. Como nos Agentes de área, a frase sem citação literal sai e o resto
fica (issue #107). A integração só sai se mantiver pelo menos metade das frases e citar Trechos das
duas áreas; senão, se a checagem reprovar ou se não houver LLM, as respostas ficam lado a lado, cada
uma com as suas citações, renumeradas.
"""

from dataclasses import dataclass, field
import json
import re
from typing import Any, Callable, Dict, List, Optional, Sequence

from src.agent.guardrails import UNIDADE_DE_QUANTIDADE
from src.config import RESUMO_MAX_SUGESTOES
from src.guardrails.injection import has_prompt_injection
from src.models.schemas import RetrievedChunk
from src.multimodal.pdf import numeros_preservados
from src.rag.verificador.citacoes import (
    dividir_frases,
    filtrar_citacoes_literais,
    normalizar_frases_citadas,
    verificar_citacoes,
)
from src.retrieval.hybrid_retriever import normalize_text

LLMJson = Callable[[str, str], Optional[Dict[str, Any]]]

NOMES_DAS_AREAS = {"nutricao": "Nutrição", "saude_fisica": "Saúde Física", "estudos": "Estudos"}
MARCADOR_T = re.compile(r"\[T(\d+)\]")

SISTEMA_SINCRONIZADOR = """Você junta as respostas de especialistas (Nutrição, Saúde Física e Estudos) numa resposta única para a mesma pergunta.
Use SÓ o que as respostas e os trechos dizem. Não acrescente fato, número ou recomendação que não esteja nos trechos. Cruze as informações quando elas se completam (por exemplo, alimentação, exercício e rotina de estudos), sem prescrever nada a uma pessoa.
Use informação de todas as áreas respondidas.
Responda SÓ com JSON: {"evidence_summary": [{"frase": "...", "trechos": [números dos trechos], "citacao": "pedaço COPIADO SEM ALTERAR (pelo menos 5 palavras seguidas) de um desses trechos"}]}
A citação vem SEMPRE do campo "trechos" (o texto original da fonte), nunca do campo "respostas", que é uma paráfrase. Não cite [GRAFO] nem [TACO]: aqui só valem os trechos numerados.
Escreva em português; a citação fica no idioma do trecho, mesmo quando ele está em inglês."""


@dataclass
class RespostaDeArea:
    area: str
    texto: str
    trechos: List[RetrievedChunk] = field(default_factory=list)


@dataclass
class Sincronizacao:
    texto: str
    modo: str  # "area_unica", "integrada" ou "lado_a_lado"
    trechos: List[RetrievedChunk] = field(default_factory=list)
    # Por que ficou lado a lado (issue #107): "sem_llm", "area_sem_trechos", "llm_falhou[:<erro>]",
    # "formato_invalido", "frase_sem_citacao_literal", "citacao_invalida", "texto_vazio" ou
    # "uma_area_so". Na integrada, None; `detalhes` lista as frases removidas pela checagem.
    motivo: Optional[str] = None
    # Na falha de citação: o que a checagem apontou (frases removidas e problemas), para o diagnóstico.
    detalhes: List[str] = field(default_factory=list)
    sugestoes: List[Dict[str, str]] = field(default_factory=list)


# Fração mínima das frases do LLM que precisa sobreviver à checagem de citação literal (issue #107).
FRACAO_MINIMA_DE_FRASES = 0.5


def _renumerar(texto: str, deslocamento: int) -> str:
    return MARCADOR_T.sub(lambda m: f"[T{int(m.group(1)) + deslocamento}]", texto)


def _lado_a_lado(respostas: Sequence[RespostaDeArea], motivo: Optional[str] = None,
                 detalhes: Optional[List[str]] = None) -> Sincronizacao:
    partes, trechos = [], []
    for r in respostas:
        partes.append(f"**{NOMES_DAS_AREAS.get(r.area, r.area)}**\n{_renumerar(r.texto, len(trechos))}")
        trechos.extend(r.trechos)
    return Sincronizacao(texto="\n\n".join(partes), modo="lado_a_lado", trechos=trechos, motivo=motivo,
                         detalhes=list(detalhes or []))


def sincronizar(pergunta: str, respostas: Sequence[RespostaDeArea], llm: Optional[LLMJson]) -> Sincronizacao:
    if len(respostas) < 2:
        unica = respostas[0] if respostas else RespostaDeArea(area="", texto="")
        return Sincronizacao(texto=unica.texto, modo="area_unica", trechos=list(unica.trechos))
    lado_a_lado = _lado_a_lado(respostas)
    if llm is None:
        return _lado_a_lado(respostas, "sem_llm")
    if not all(r.trechos for r in respostas):
        return _lado_a_lado(respostas, "area_sem_trechos")
    fontes = {f"T{i}": t.chunk.raw_text for i, t in enumerate(lado_a_lado.trechos, start=1)}
    usuario = json.dumps({
        "pergunta": pergunta,
        "respostas": lado_a_lado.texto,
        "trechos": [f"[{rotulo}] {texto}" for rotulo, texto in fontes.items()],
    }, ensure_ascii=False)
    try:
        bruto = llm(SISTEMA_SINCRONIZADOR, usuario)
    except Exception as exc:
        bruto, erro = None, type(exc).__name__
    else:
        erro = getattr(llm, "ultimo_erro", None)
    if bruto is None:
        return _lado_a_lado(respostas, f"llm_falhou:{erro}" if erro else "llm_falhou")
    if not isinstance(bruto, dict) or not isinstance(bruto.get("evidence_summary"), list):
        return _lado_a_lado(respostas, "formato_invalido")
    filtrada, ajustes = filtrar_citacoes_literais(bruto, fontes)
    removidas = [a for a in ajustes if a["motivo"] != "rotulo_corrigido"]
    detalhes = [f"{a['motivo']}: {a.get('frase', '')} | citação: {a.get('citacao', '')}" for a in removidas]
    mantidas = len(filtrada.get("evidence_summary") or [])
    if removidas and mantidas < FRACAO_MINIMA_DE_FRASES * (mantidas + len(removidas)):
        # Sobrou menos da metade: a integração perderia boa parte do que os agentes trouxeram.
        return _lado_a_lado(respostas, "frase_sem_citacao_literal", detalhes)
    resposta = normalizar_frases_citadas(filtrada)
    verificacao = verificar_citacoes(resposta, len(lado_a_lado.trechos))
    texto = str(resposta.get("evidence_summary") or "").strip()
    if not texto:
        return _lado_a_lado(respostas, "texto_vazio", detalhes)
    if not verificacao.valida:
        return _lado_a_lado(respostas, "citacao_invalida", detalhes + list(verificacao.problemas))
    # Cada área precisa de ao menos um Trecho citado: senão a "integração" seria só uma das áreas.
    citados = {int(n) for n in MARCADOR_T.findall(texto)}
    inicio = 1
    for r in respostas:
        if not citados & set(range(inicio, inicio + len(r.trechos))):
            return _lado_a_lado(respostas, "uma_area_so", detalhes)
        inicio += len(r.trechos)
    return Sincronizacao(texto=texto, modo="integrada", trechos=lado_a_lado.trechos, detalhes=detalhes)


# ---------------------------------------------------------------------------
# Resumo semanal sincronizado entre áreas (issue #181, adendo ao ADR 0005)
# ---------------------------------------------------------------------------

CONECTIVOS_CAUSAIS = re.compile(
    r"\b("
    r"por causa d[aeo]s?"
    r"|por causa que"
    r"|causou|causa|causam|causando"
    r"|levou a|levaram a|leva a|levando a"
    r"|provocou|provoca|provocam|provocando"
    r"|gerou|geraram|gera|geram|gerando"
    r"|resultou em|resultaram em|resulta em"
    r"|em decorrencia d[aeo]s?"
    r"|decorrente d[aeo]s?"
    r"|devido a(?:os?|s)?"
    r"|fez com que|fizeram com que"
    r"|acarretou|acarretam|acarreta"
    r"|determinou|determinaram"
    r"|contribu(?:iu|i|em|iram|indo) para"
    r"|impact(?:ou|a|am|ando)"
    r"|prejudic(?:ou|a|am|ando)"
    r"|compromet(?:eu|e|em|endo)"
    r"|reflet(?:iu|e|em) (?:em|na|no|nos|nas)"
    r"|em consequencia d[aeo]s?|como consequencia d[aeo]s?"
    r"|explica(?:m|ou)? (?:o|a|os|as|por que)"
    r"|motivo pelo qual"
    r"|consequentemente"
    r"|em razao d[aeo]s?"
    r")\b",
    re.IGNORECASE,
)

_PRESCRICAO_OU_META_CALORICA = re.compile(
    r"\b("
    r"meta calorica|metas caloricas|calorias? diarias?|deficit calorico|superavit calorico"
    r"|reduz(?:a|ir) calorias|cort(?:e|ar) calorias"
    r"|prescrev\w*|diagnostico|diagnosticar"
    r"|tome \d+|coma \d+|beba \d+|faca \d+|consuma \d+|ingira \d+"
    r"|beba pelo menos"
    r"|voce deve (?:comer|beber|tomar|treinar|fazer|consumir|ingerir)"
    r"|seu (?:cardapio|treino|plano alimentar) deve"
    r")\b"
    r"|\b\d+(?:[.,]\d+)?\s*(?:series|repeticoes|capsulas?|comprimidos?|gotas|copos)\b",
    re.IGNORECASE,
)

_QUANTIDADE_EM_SUGESTAO = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:"
    r"calorias?|kcal|cal|porc(?:ao|oes)|vezes|minutos?|horas?|dias?|blocos?|refeic(?:ao|oes)"
    r"|litros?|copos?|series|repeticoes|capsulas?|comprimidos?|gotas?"
    r")\b"
    r"|\b(?:meta de \d+|estude(?: por)? \d+|treine \d+|durma \d+)\b",
    re.IGNORECASE,
)

SISTEMA_SINCRONIZADOR_RESUMO = """Você é o Sincronizador do CULTIVA para o resumo semanal das áreas ativas (Nutrição, Saúde Física e Estudos).
Recebe os resumos já validados por área, fatos consentidos da pessoa (se houver) e eventuais trechos científicos numerados ([T1]..[Tn]).

REGRAS OBRIGATÓRIAS:
1. Tom acolhedor, próximo e não culpabilizador (ou direto, quando "tom" for "direto"), falando com "você" sem julgamento nem pressão (RF-IA10).
2. NUNCA afirme causalidade (RF-IA08): NÃO use "por causa de", "causou", "levou a", "provocou", "devido a", "resultou em" ou equivalentes. Apenas descreva padrões observados na mesma semana.
3. Separe explicitamente o que foi REGISTRADO pelo usuário do que é ESTIMATIVA ou referência (RF-IA05).
4. Use APENAS os números e informações recebidos das áreas. Não invente dados nem inclua áreas que não foram enviadas.
5. Se incluir alguma frase explicativa de saúde/hábito baseada nos trechos, ela DEVE citar "trechos": [números] e "citacao": pedaço COPIADO SEM ALTERAR (mínimo 5 palavras seguidas) de um trecho entregue (RN04). Para frases que apenas descrevem os registros da semana, use "trechos": [] e "citacao": "".
6. Proponha no máximo 3 sugestões organizacionais e NÃO prescritivas (RF-IA07, RN01, RF-IA11): sem quantidades, sem doses, sem metas calóricas e sem ordens médicas/nutricionais.

Responda APENAS com JSON válido:
{
  "frases": [{"frase": "...", "trechos": [], "citacao": ""}],
  "sugestoes": [{"area": "nutricao|saude_fisica|estudos|geral", "titulo": "...", "descricao": "..."}]
}"""


def contem_causalidade(texto: str) -> bool:
    """Identifica conectivos ou expressões causais proibidas pelo RF-IA08."""
    return bool(CONECTIVOS_CAUSAIS.search(normalize_text(texto or "")))


def filtrar_frases_causais(texto: str) -> str:
    """Remove frases que contenham causalidade explícita, preservando quebras de parágrafo."""
    paragrafos: List[str] = []
    for paragrafo in (texto or "").split("\n\n"):
        mantidas = [f for f in dividir_frases(paragrafo) if not contem_causalidade(f)]
        if mantidas:
            paragrafos.append(" ".join(mantidas).strip())
    return "\n\n".join(paragrafos).strip()


def sugestao_prescritiva_ou_com_quantidade(texto: str) -> bool:
    """Detecta quantidades, doses, metas calóricas ou imperativos prescritivos proibidos (RN01, RF-IA11)."""
    bruto = texto or ""
    if UNIDADE_DE_QUANTIDADE.search(bruto):
        return True
    normalizado = normalize_text(bruto)
    return bool(_PRESCRICAO_OU_META_CALORICA.search(normalizado) or _QUANTIDADE_EM_SUGESTAO.search(normalizado))


def frase_prescritiva(texto: str) -> bool:
    """Detecta ordens individuais, prescrições ou diagnósticos em frases (permite unidades dos registros)."""
    return bool(_PRESCRICAO_OU_META_CALORICA.search(normalize_text(texto or "")))


def sugestao_valida(titulo: str, descricao: str, area: str, areas_ativas: Sequence[str]) -> bool:
    """Confere se uma sugestão semanal é organizacional, segura, consentida e não prescritiva."""
    if not titulo or not descricao:
        return False
    if area != "geral" and area not in areas_ativas:
        return False
    combinado = f"{titulo} {descricao}"
    if has_prompt_injection(combinado):
        return False
    if contem_causalidade(combinado):
        return False
    if sugestao_prescritiva_ou_com_quantidade(combinado):
        return False
    return True


def validar_sugestoes_resumo(
    brutas: Any,
    areas_ativas: Sequence[str],
    max_sugestoes: int = RESUMO_MAX_SUGESTOES,
) -> List[Dict[str, str]]:
    """Filtra, normaliza e limita as sugestões organizacionais a no máximo `max_sugestoes` (padrão 3)."""
    if not isinstance(brutas, list):
        return []
    saida: List[Dict[str, str]] = []
    titulos_vistos: set = set()
    for item in brutas:
        if not isinstance(item, dict):
            continue
        titulo = " ".join(str(item.get("titulo") or "").split())[:120]
        descricao = " ".join(str(item.get("descricao") or "").split())[:240]
        area = str(item.get("area") or "geral").strip()
        if area in NOMES_DAS_AREAS and area not in areas_ativas:
            # Descarta sugestão rotulada com área não consentida (em vez de rebaixar para "geral").
            continue
        if area not in ("geral", *areas_ativas):
            area = "geral"
        if not sugestao_valida(titulo, descricao, area, areas_ativas):
            continue
        chave = normalize_text(titulo)
        if chave in titulos_vistos:
            continue
        titulos_vistos.add(chave)
        saida.append({
            "id": f"sug-{len(saida) + 1}",
            "area": area,
            "titulo": titulo,
            "descricao": descricao,
        })
        if len(saida) >= max_sugestoes:
            break
    return saida


def validar_item_explicativo(item: Dict[str, Any], fontes: Dict[str, str]) -> Optional[str]:
    """Valida uma única frase explicativa contra as fontes [T#] via citação literal (RN04)."""
    if not fontes:
        return None
    filtrada, _ = filtrar_citacoes_literais({"evidence_summary": [item]}, fontes)
    if not filtrada.get("evidence_summary"):
        return None
    norm = normalizar_frases_citadas(filtrada).get("evidence_summary") or ""
    if not norm:
        return None
    verif = verificar_citacoes({"evidence_summary": norm}, len(fontes))
    return str(norm).strip() if verif.valida else None


def _validar_frases_resumo(
    itens: Any,
    base_registros: str,
    fontes: Dict[str, str],
) -> Optional[str]:
    """Valida frases do resumo sincronizado: sem causalidade, números preservados e citação literal quando há [T#]."""
    if not isinstance(itens, list) or not itens:
        return None
    finais: List[str] = []
    for item in itens:
        if not isinstance(item, dict):
            return None
        frase = " ".join(str(item.get("frase") or "").split())
        if not frase or contem_causalidade(frase) or frase_prescritiva(frase) or has_prompt_injection(frase):
            continue
        refs = item.get("trechos") or []
        if refs:
            validada = validar_item_explicativo(
                {"frase": frase, "trechos": refs, "citacao": item.get("citacao") or ""},
                fontes,
            )
            if validada and not contem_causalidade(validada) and not frase_prescritiva(validada):
                finais.append(validada)
        elif numeros_preservados(frase, base_registros):
            finais.append(frase)
    texto = " ".join(finais).strip()
    return texto or None


def sincronizar_resumo_semanal(
    resumos_area: Sequence[RespostaDeArea],
    base_registros: str,
    fatos: Sequence[str],
    tom: str,
    llm: Optional[LLMJson],
) -> Sincronizacao:
    """Concilia os resumos semanais de duas ou mais áreas sem afirmar causalidade (RF-IA08, RF-IA09)."""
    if len(resumos_area) < 2:
        unica = resumos_area[0] if resumos_area else RespostaDeArea(area="", texto="")
        return Sincronizacao(texto=unica.texto, modo="area_unica", trechos=list(unica.trechos))

    lado_a_lado = _lado_a_lado(resumos_area)
    if llm is None:
        return _lado_a_lado(resumos_area, "sem_llm")

    fontes = {f"T{i}": t.chunk.raw_text for i, t in enumerate(lado_a_lado.trechos, start=1)}
    usuario = json.dumps(
        {
            "tom": tom,
            "resumos_por_area": [
                {"area": r.area, "nome": NOMES_DAS_AREAS.get(r.area, r.area), "resumo": r.texto}
                for r in resumos_area
            ],
            "fatos_consentidos": list(fatos),
            "trechos": [f"[{rotulo}] {texto}" for rotulo, texto in fontes.items()],
        },
        ensure_ascii=False,
    )
    try:
        bruto = llm(SISTEMA_SINCRONIZADOR_RESUMO, usuario)
    except Exception as exc:
        return _lado_a_lado(resumos_area, f"llm_falhou:{type(exc).__name__}")
    if bruto is None:
        erro = getattr(llm, "ultimo_erro", None)
        return _lado_a_lado(resumos_area, f"llm_falhou:{erro}" if erro else "llm_falhou")
    if not isinstance(bruto, dict):
        return _lado_a_lado(resumos_area, "formato_invalido")

    sugestoes_brutas = validar_sugestoes_resumo(
        bruto.get("sugestoes"),
        [r.area for r in resumos_area],
    )
    texto_validado = _validar_frases_resumo(bruto.get("frases"), base_registros, fontes)
    if not texto_validado:
        fallback = _lado_a_lado(resumos_area, "validacao_reprovada")
        fallback.sugestoes = sugestoes_brutas
        return fallback

    return Sincronizacao(
        texto=texto_validado,
        modo="integrada",
        trechos=lado_a_lado.trechos,
        sugestoes=sugestoes_brutas,
    )
