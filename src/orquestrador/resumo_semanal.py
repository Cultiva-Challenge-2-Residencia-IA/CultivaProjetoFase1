"""Resumo semanal sincronizado entre as áreas ativas (issue #181, adendo ao ADR 0005).

O App envia os agregados dos últimos 7 dias apenas das áreas com consentimento ativo.
Cada área descreve somente seus próprios registros (separando registro de estimativa, RF-IA05),
cita fontes aprovadas em eventuais frases explicativas (RN04), e o Sincronizador concilia
as áreas sem afirmar causalidade (RF-IA08), com tom acolhedor e não culpabilizador (RF-IA10)
e até 3 sugestões organizacionais não prescritivas (RF-IA07, RN01, RF-IA11).

Privacidade (RNF05): nenhum agregado enviado é gravado em SQLite, logs ou Langfuse.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import contextvars
from datetime import date, datetime, timezone
import hashlib
import json
import time
from typing import Any, Callable, Dict, List, Literal, Mapping, Optional, Sequence, Tuple

from pydantic import BaseModel, Field, field_validator, model_validator

from src.agent.contexto_externo import (
    EXIGE_LLM,
    EXTERNO_PERMITIDO,
    LIMITE_EXTERNO,
    limite_externo_atingido,
)
from src.agent.estado_ollama import estado_por_mensagem
from src.agent.groq_json import externo_liberado
from src.agent.llm_client import IaIndisponivel
from src.config import (
    AGENTES_EM_PARALELO,
    FATOS_PRAZO_DIAS,
    MEMORIA_PADRAO,
    RESUMO_MAX_DIAS,
    RESUMO_MAX_SUGESTOES,
    RESUMO_MAX_TEXTO,
    RESUMO_MIN_DIAS_PADRAO,
)
from src.guardrails.injection import has_prompt_injection
from src.guardrails.pii import mascarar_dados_pessoais
from src.models.schemas import RetrievedChunk
from src.multimodal.pdf import numeros, numeros_preservados
from src.observabilidade import (
    atributos_do_trace,
    definir_texto_permitido,
    observacao,
    ocultar_contexto_app,
    ocultar_fatos,
    restaurar_texto_permitido,
)
from src.orquestrador.contexto_app import CHECKIN_POR_AREA
from src.orquestrador.fatos import CATEGORIA_CONDICAO_SAUDE, FatoDoUsuario, fato_seguro
from src.orquestrador.roteamento import AREA_ESTUDOS, AREA_NUTRICAO, AREA_SAUDE_FISICA, AREAS
from src.orquestrador.sincronizador import (
    NOMES_DAS_AREAS,
    RespostaDeArea,
    _lado_a_lado,
    contem_causalidade,
    filtrar_frases_causais,
    frase_prescritiva,
    sincronizar_resumo_semanal,
    validar_item_explicativo,
    validar_sugestoes_resumo,
)
from src.rag.verificador.citacoes import citacoes_do_texto, em_notas, numeracao_das_notas

AreaPermitida = Literal["nutricao", "saude_fisica", "estudos"]
AreaSugestao = Literal["nutricao", "saude_fisica", "estudos", "geral"]
LLMJson = Callable[[str, str], Optional[Dict[str, Any]]]

AVISO_POUCOS_DADOS = (
    "Ainda há poucos dados registrados nesta semana (menos de 3 dias), por isso não é possível "
    "observar padrões entre os dias ou entre as áreas. Quando fizer sentido na sua rotina, registrar "
    "mais alguns dias ajuda a acompanhar sua semana com mais clareza, no seu ritmo."
)

_CONSULTA_RAG_POR_AREA: Dict[str, str] = {
    AREA_NUTRICAO: "hidratação adequada consumo de água e regularidade das refeições",
    AREA_SAUDE_FISICA: "regularidade de atividade física semanal treino e recuperação",
    AREA_ESTUDOS: "estratégias de estudo revisão espaçada e organização do foco",
}

# Identifica o resumo no registro de entregas de fatos, que não tem Conversa (RF-IA09).
CONVERSA_DO_RESUMO = "resumo-semanal"

SISTEMA_RESUMO_AREA = """Você descreve os registros semanais de uma única área do CULTIVA (Nutrição, Saúde Física ou Estudos).
REGRAS:
1. Descreva APENAS os números e dados enviados para esta área. Nunca invente números ou resultados.
2. Separe explicitamente o que foi REGISTRADO pelo usuário do que é ESTIMATIVA ou referência (RF-IA05).
3. Use tom acolhedor e não culpabilizador (ou direto, se "tom" for "direto"), sem julgamento nem pressão (RF-IA10).
4. NUNCA afirme causalidade (RF-IA08): proibido "por causa de", "causou", "levou a", "provocou", "devido a", "resultou em".
5. Se houver "trechos" ([T1], [T2]...) e você escrever uma frase explicativa educativa, ela DEVE trazer "trechos": [números] e "citacao": pedaço COPIADO SEM ALTERAR (mínimo 5 palavras seguidas) do trecho. Sem trecho adequado, não inclua frase explicativa.
6. Em "sugestoes" (no máximo 3), proponha apenas ideias organizacionais simples, SEM quantidades, SEM doses e SEM metas calóricas.

Responda APENAS com JSON válido:
{
  "frases_registro": ["..."],
  "frases_explicativas": [{"frase": "...", "trechos": [1], "citacao": "..."}],
  "sugestoes": [{"area": "...", "titulo": "...", "descricao": "..."}]
}"""

SISTEMA_RESUMO_POUCOS_DADOS = """Você escreve um resumo semanal curto e acolhedor do CULTIVA para uma semana com poucos dias de registro (menos de 3 dias).
REGRAS:
1. Diga claramente que há poucos dados registrados para identificar padrões, sem inventar correlações e sem culpa (RF-IA08, RF-IA10).
2. Cite apenas os números enviados, separando registro de estimativa (RF-IA05).
3. NUNCA afirme causalidade nem prescreva quantidades, doses ou metas calóricas.
4. Sugira no máximo 2 ideias organizacionais leves para facilitar os próximos registros.

Responda APENAS com JSON válido:
{
  "frases": ["..."],
  "sugestoes": [{"area": "geral", "titulo": "...", "descricao": "..."}]
}"""


def _texto_limpo(valor: Optional[str]) -> Optional[str]:
    if valor is None:
        return None
    limpo = " ".join(valor.split()).strip()
    if not limpo or has_prompt_injection(limpo):
        return None
    return limpo


def _fmt_num(valor: Optional[float]) -> str:
    if valor is None:
        return ""
    if float(valor).is_integer():
        return str(int(valor))
    return f"{valor:.1f}".rstrip("0").rstrip(".")


class PeriodoResumoSemanal(BaseModel):
    inicio: date
    fim: date
    dias_registrados: Optional[int] = Field(default=None, ge=0, le=RESUMO_MAX_DIAS)

    @model_validator(mode="after")
    def _validar_intervalo(self) -> "PeriodoResumoSemanal":
        if self.inicio > self.fim:
            raise ValueError("A data de início do período não pode ser maior que a data de fim.")
        if (self.fim - self.inicio).days + 1 > RESUMO_MAX_DIAS:
            raise ValueError(f"O período do resumo semanal não pode exceder {RESUMO_MAX_DIAS} dias.")
        return self


class CheckinSemanal(BaseModel):
    dias_registrados: int = Field(default=0, ge=0, le=RESUMO_MAX_DIAS)
    humor_medio: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    energia_media: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    estresse_medio: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    humor_resumo: Optional[str] = Field(default=None, max_length=RESUMO_MAX_TEXTO)
    energia_resumo: Optional[str] = Field(default=None, max_length=RESUMO_MAX_TEXTO)
    estresse_resumo: Optional[str] = Field(default=None, max_length=RESUMO_MAX_TEXTO)
    estimado: bool = False


class AguaSemanal(BaseModel):
    dias_registrados: int = Field(default=0, ge=0, le=RESUMO_MAX_DIAS)
    media_diaria_ml: Optional[float] = Field(default=None, ge=0.0, le=15000.0)
    meta_diaria_ml: Optional[float] = Field(default=None, ge=0.0, le=15000.0)
    dias_meta_atingida: int = Field(default=0, ge=0, le=RESUMO_MAX_DIAS)
    totais_diarios_ml: List[float] = Field(default_factory=list, max_length=RESUMO_MAX_DIAS)
    estimada: bool = False

    @field_validator("totais_diarios_ml")
    @classmethod
    def _validar_totais(cls, valores: List[float]) -> List[float]:
        for v in valores:
            if v < 0.0 or v > 15000.0:
                raise ValueError("Total diário de água deve estar entre 0 e 15000 ml.")
        return valores


class RefeicoesSemanal(BaseModel):
    registradas: int = Field(default=0, ge=0, le=100)
    parciais: int = Field(default=0, ge=0, le=100)
    puladas: int = Field(default=0, ge=0, le=100)
    estimadas: int = Field(default=0, ge=0, le=100)


class NutricaoSemanal(BaseModel):
    dias_registrados: int = Field(default=0, ge=0, le=RESUMO_MAX_DIAS)
    agua: Optional[AguaSemanal] = None
    refeicoes: Optional[RefeicoesSemanal] = None


class SaudeFisicaSemanal(BaseModel):
    dias_registrados: int = Field(default=0, ge=0, le=RESUMO_MAX_DIAS)
    treinos_concluidos: int = Field(default=0, ge=0, le=50)
    treinos_planejados: Optional[int] = Field(default=None, ge=0, le=50)
    minutos_ativos: Optional[int] = Field(default=None, ge=0, le=10080)
    estimados: bool = False


class EstudosSemanal(BaseModel):
    dias_registrados: int = Field(default=0, ge=0, le=RESUMO_MAX_DIAS)
    minutos_foco: int = Field(default=0, ge=0, le=10080)
    tarefas_concluidas: int = Field(default=0, ge=0, le=200)
    tarefas_planejadas: Optional[int] = Field(default=None, ge=0, le=200)
    estimados: bool = False


class PedidoResumoSemanal(BaseModel):
    usuario_id: Optional[str] = Field(default=None, min_length=1, max_length=200)
    periodo: PeriodoResumoSemanal
    areas_consentidas: Optional[List[AreaPermitida]] = Field(default_factory=list, max_length=3)
    checkin: Optional[CheckinSemanal] = None
    nutricao: Optional[NutricaoSemanal] = None
    saude_fisica: Optional[SaudeFisicaSemanal] = None
    estudos: Optional[EstudosSemanal] = None
    tom: Optional[Literal["acolhedor", "direto"]] = "acolhedor"
    permitir_externo: bool = False
    compartilhar_texto: bool = False


class SugestaoSemanal(BaseModel):
    id: str
    area: AreaSugestao
    titulo: str
    descricao: str
    editavel: bool = True


class ResumoDeArea(BaseModel):
    area: AreaPermitida
    texto: str
    registros: List[str] = Field(default_factory=list)
    estimativas: List[str] = Field(default_factory=list)
    citacoes: List[str] = Field(default_factory=list)


class RespostaResumoSemanal(BaseModel):
    texto: str
    por_area: Dict[str, ResumoDeArea] = Field(default_factory=dict)
    sugestoes: List[SugestaoSemanal] = Field(default_factory=list)
    fatos_usados: List[dict] = Field(default_factory=list)
    periodo: PeriodoResumoSemanal
    poucos_dados: bool = False
    citacoes: List[str] = Field(default_factory=list)
    modo_sincronizacao: str = "area_unica"
    tempos: Dict[str, float] = Field(default_factory=dict)


def _areas_consentidas(pedido: PedidoResumoSemanal) -> List[str]:
    permitidas = set(pedido.areas_consentidas or ())
    if not permitidas:
        return []
    com_bloco = [a for a in AREAS if a in permitidas and getattr(pedido, a, None) is not None]
    if com_bloco:
        return com_bloco
    return [a for a in AREAS if a in permitidas] if pedido.checkin is not None else []


def _dias_efetivos(pedido: PedidoResumoSemanal, areas_ativas: Sequence[str]) -> int:
    candidatos = [pedido.periodo.dias_registrados or 0]
    if pedido.checkin is not None:
        candidatos.append(pedido.checkin.dias_registrados)
    for area in areas_ativas:
        bloco = getattr(pedido, area, None)
        if bloco is not None:
            candidatos.append(bloco.dias_registrados)
    return max(candidatos, default=0)


def _projetar_checkin_semanal(checkin: Optional[CheckinSemanal], area: str) -> Tuple[List[str], List[str]]:
    """Projeta apenas os campos do check-in pertinentes à área (RF-IA09), separando registro e estimativa."""
    if checkin is None:
        return [], []
    permitidos = set(CHECKIN_POR_AREA.get(area, ()))
    partes: List[str] = []
    if "humor" in permitidos:
        resumo = _texto_limpo(checkin.humor_resumo)
        if checkin.humor_medio is not None:
            partes.append(f"humor médio {_fmt_num(checkin.humor_medio)}/10")
        elif resumo:
            partes.append(f"humor {resumo}")
    if "energia" in permitidos:
        resumo = _texto_limpo(checkin.energia_resumo)
        if checkin.energia_media is not None:
            partes.append(f"energia média {_fmt_num(checkin.energia_media)}/10")
        elif resumo:
            partes.append(f"energia {resumo}")
    if "estresse" in permitidos:
        resumo = _texto_limpo(checkin.estresse_resumo)
        if checkin.estresse_medio is not None:
            partes.append(f"estresse médio {_fmt_num(checkin.estresse_medio)}/10")
        elif resumo:
            partes.append(f"estresse {resumo}")
    if not partes:
        return [], []
    frase = f"Check-ins ({checkin.dias_registrados} dias): {', '.join(partes)}."
    if checkin.estimado:
        return [], [f"Estimativa de check-in: {frase}"]
    return [f"Registro de check-in: {frase}"], []


def _dados_deterministas_area(pedido: PedidoResumoSemanal, area: str) -> Tuple[List[str], List[str]]:
    """Constrói listas separadas de `registros` e `estimativas` (RF-IA05) para uma área."""
    registros, estimativas = _projetar_checkin_semanal(pedido.checkin, area)

    if area == AREA_NUTRICAO and pedido.nutricao is not None:
        bloco = pedido.nutricao
        if bloco.agua is not None:
            a = bloco.agua
            media = a.media_diaria_ml
            if media is None and a.totais_diarios_ml:
                media = round(sum(a.totais_diarios_ml) / len(a.totais_diarios_ml), 1)
            partes_agua = [f"{a.dias_registrados} dias registrados"]
            if media is not None:
                partes_agua.append(f"média de {_fmt_num(media)} ml/dia")
            if a.meta_diaria_ml is not None:
                partes_agua.append(f"meta de referência {_fmt_num(a.meta_diaria_ml)} ml/dia")
                partes_agua.append(f"meta atingida em {a.dias_meta_atingida} dias")
            linha = f"Água: {', '.join(partes_agua)}."
            if a.estimada:
                estimativas.append(f"Estimativa — {linha}")
            else:
                registros.append(f"Registro — {linha}")
        if bloco.refeicoes is not None:
            r = bloco.refeicoes
            registros.append(
                f"Registro — Refeições: {r.registradas} registradas, {r.parciais} parciais e {r.puladas} puladas."
            )
            if r.estimadas > 0:
                estimativas.append(f"Estimativa — Refeições estimadas pelo sistema/usuário: {r.estimadas}.")

    elif area == AREA_SAUDE_FISICA and pedido.saude_fisica is not None:
        sf = pedido.saude_fisica
        partes_sf = [f"{sf.treinos_concluidos} treinos concluídos"]
        if sf.treinos_planejados is not None:
            partes_sf.append(f"de {sf.treinos_planejados} planejados")
        if sf.minutos_ativos is not None:
            partes_sf.append(f"{sf.minutos_ativos} minutos ativos")
        partes_sf.append(f"em {sf.dias_registrados} dias")
        linha = f"Treinos: {', '.join(partes_sf)}."
        if sf.estimados:
            estimativas.append(f"Estimativa — {linha}")
        else:
            registros.append(f"Registro — {linha}")

    elif area == AREA_ESTUDOS and pedido.estudos is not None:
        es = pedido.estudos
        partes_es = [f"{es.minutos_foco} minutos de foco", f"{es.tarefas_concluidas} tarefas concluídas"]
        if es.tarefas_planejadas is not None:
            partes_es.append(f"de {es.tarefas_planejadas} planejadas")
        partes_es.append(f"em {es.dias_registrados} dias")
        linha = f"Estudos: {', '.join(partes_es)}."
        if es.estimados:
            estimativas.append(f"Estimativa — {linha}")
        else:
            registros.append(f"Registro — {linha}")

    if not registros and not estimativas:
        registros.append(f"Registro — {NOMES_DAS_AREAS.get(area, area)}: sem eventos lançados neste período.")
    return registros, estimativas


def _trechos_para_area(agentes: Optional[Mapping[str, Any]], area: str, top_k: int = 2) -> List[RetrievedChunk]:
    agente = (agentes or {}).get(area)
    if agente is None:
        return []
    if not getattr(agente, "chunks", None):
        return []
    retriever = getattr(agente, "retriever", None)
    consulta = _CONSULTA_RAG_POR_AREA.get(area)
    if retriever is None or not consulta:
        return []
    try:
        return list(retriever.retrieve(consulta, top_k=top_k))
    except Exception:
        return []


def _id_anonimo(usuario_id: str) -> str:
    return hashlib.sha256(usuario_id.encode("utf-8")).hexdigest()[:16]


def _chamar_llm_ou_503(
    llm: Optional[LLMJson],
    sistema: str,
    usuario: str,
    permitir_externo: bool,
    exigir_llm: bool = True,
) -> Optional[Dict[str, Any]]:
    if llm is None:
        if not exigir_llm:
            return None
        raise IaIndisponivel(
            externo_disponivel=externo_liberado() and not permitir_externo,
            limite_externo=limite_externo_atingido(),
        )
    bruto = llm(sistema, usuario)
    if bruto is None:
        if not exigir_llm:
            return None
        raise IaIndisponivel(
            externo_disponivel=externo_liberado() and not permitir_externo,
            limite_externo=limite_externo_atingido(),
        )
    return bruto if isinstance(bruto, dict) else {}


def _filtrar_fatos_consentidos(
    usuario_id: str,
    areas_ativas: Sequence[str],
    fatos_store: Any,
    memoria_padrao: str,
    prazo_fatos_dias: int,
    relogio: Callable[[], datetime],
) -> List[FatoDoUsuario]:
    if fatos_store is None or not areas_ativas:
        return []
    registrado = fatos_store.consentimento(usuario_id)
    if registrado is not None:
        memoria, saude = registrado
    else:
        memoria = memoria_padrao in ("ligada", "ligada_com_saude")
        saude = memoria_padrao == "ligada_com_saude"
    if not memoria:
        return []
    validos = fatos_store.validos(usuario_id, relogio(), prazo_fatos_dias, incluir_saude=saude)
    tem_saude_ativa = any(a in (AREA_NUTRICAO, AREA_SAUDE_FISICA) for a in areas_ativas)
    permitidos = [
        f for f in validos
        if (f.area in areas_ativas or (f.categoria == CATEGORIA_CONDICAO_SAUDE and saude and tem_saude_ativa))
        and fato_seguro(f.texto)
    ]
    ocultar_fatos((f.texto, f.categoria) for f in permitidos)
    return permitidos


def _fatos_da_area(area: str, fatos: Sequence[FatoDoUsuario]) -> List[FatoDoUsuario]:
    """O que o resumo de uma área recebe (RF-IA09). Não há pergunta para a reescrita escolher, então a
    escolha é por área: os fatos dela, e a condição de saúde só em Nutrição e Saúde Física (adendo ao ADR 0005)."""
    recebe_saude = area in (AREA_NUTRICAO, AREA_SAUDE_FISICA)
    return [f for f in fatos if f.area == area or (recebe_saude and f.categoria == CATEGORIA_CONDICAO_SAUDE)]


def _descrever_area(
    area: str,
    registros: List[str],
    estimativas: List[str],
    trechos: List[RetrievedChunk],
    fatos_area: Sequence[FatoDoUsuario],
    tom: str,
    llm: Optional[LLMJson],
    permitir_externo: bool,
    exigir_llm: bool = True,
) -> Tuple[str, List[Dict[str, str]]]:
    """Gera e valida o texto da área + sugestões candidatas."""
    base_numeros = " ".join(registros + estimativas)
    fontes = {f"T{i}": t.chunk.raw_text for i, t in enumerate(trechos, start=1)}
    payload = {
        "area": area,
        "nome_area": NOMES_DAS_AREAS.get(area, area),
        "tom": tom,
        "registros": [mascarar_dados_pessoais(r) for r in registros],
        "estimativas": [mascarar_dados_pessoais(e) for e in estimativas],
        "fatos_consentidos": [mascarar_dados_pessoais(f.texto) for f in fatos_area],
        "trechos": [f"[{rotulo}] {texto}" for rotulo, texto in fontes.items()],
    }
    bruto = _chamar_llm_ou_503(
        llm,
        SISTEMA_RESUMO_AREA,
        json.dumps(payload, ensure_ascii=False),
        permitir_externo,
        exigir_llm=exigir_llm,
    )
    if bruto is None:
        return " ".join(registros + estimativas).strip(), []

    frases_reg: List[str] = []
    for item in bruto.get("frases_registro") or []:
        frase = " ".join(str(item or "").split())
        if (
            frase
            and not contem_causalidade(frase)
            and not frase_prescritiva(frase)
            and not has_prompt_injection(frase)
            and numeros_preservados(frase, base_numeros)
        ):
            frases_reg.append(frase)
    # A redação do LLM só substitui a lista dos registros se não perder nenhum número dela.
    if not frases_reg or not numeros(base_numeros) <= numeros(" ".join(frases_reg)):
        frases_reg = list(registros) + list(estimativas)
    elif estimativas and "estimativa" not in " ".join(frases_reg).lower():
        frases_reg.extend(estimativas)

    frases_exp: List[str] = []
    for item in bruto.get("frases_explicativas") or []:
        if not isinstance(item, dict):
            continue
        frase = " ".join(str(item.get("frase") or "").split())
        if not frase or contem_causalidade(frase) or frase_prescritiva(frase) or has_prompt_injection(frase):
            continue
        validada = validar_item_explicativo(
            {"frase": frase, "trechos": item.get("trechos") or [], "citacao": item.get("citacao") or ""},
            fontes,
        )
        if validada and not contem_causalidade(validada) and not frase_prescritiva(validada):
            frases_exp.append(validada)

    texto_area = " ".join(frases_reg + frases_exp).strip()
    sugestoes = validar_sugestoes_resumo(bruto.get("sugestoes"), [area])
    return texto_area, sugestoes


def _sugestoes_padrao(areas_ativas: Sequence[str], poucos_dados: bool) -> List[Dict[str, str]]:
    if poucos_dados:
        return [{
            "id": "sug-1",
            "area": "geral",
            "titulo": "Registrar mais alguns dias na próxima semana",
            "descricao": "Quando for prático, anote seus hábitos em pelo menos três dias para acompanhar sua rotina com mais clareza.",
        }]
    mapa = {
        AREA_NUTRICAO: {
            "area": AREA_NUTRICAO,
            "titulo": "Deixar uma garrafa visível na rotina",
            "descricao": "Ter água por perto ao longo do dia facilita lembrar dos registros sem precisar mudar sua agenda.",
        },
        AREA_SAUDE_FISICA: {
            "area": AREA_SAUDE_FISICA,
            "titulo": "Separar um horário flexível para se movimentar",
            "descricao": "Reservar janelas simples no calendário ajuda a visualizar os dias em que o treino encaixa melhor.",
        },
        AREA_ESTUDOS: {
            "area": AREA_ESTUDOS,
            "titulo": "Definir blocos curtos de revisão na semana",
            "descricao": "Distribuir as tarefas em blocos curtos ao longo dos dias reduz o acúmulo no fim da semana.",
        },
    }
    saida: List[Dict[str, str]] = []
    for area in areas_ativas:
        if area in mapa and len(saida) < RESUMO_MAX_SUGESTOES:
            item = dict(mapa[area])
            item["id"] = f"sug-{len(saida) + 1}"
            saida.append(item)
    return saida


def _finalizar_citacoes(texto_com_marcadores: str, trechos: Sequence[RetrievedChunk]) -> Tuple[str, List[str]]:
    numeracao = numeracao_das_notas(texto_com_marcadores, trechos)
    citacoes = citacoes_do_texto(texto_com_marcadores, trechos)
    return em_notas(texto_com_marcadores, numeracao), citacoes


def gerar_resumo_semanal(
    pedido: PedidoResumoSemanal,
    usuario_id: str,
    llm: Optional[LLMJson],
    agentes: Optional[Mapping[str, Any]] = None,
    fatos_store: Any = None,
    memoria_padrao: str = MEMORIA_PADRAO,
    prazo_fatos_dias: int = FATOS_PRAZO_DIAS,
    relogio: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    exigir_llm: bool = True,
    em_paralelo: bool = AGENTES_EM_PARALELO,
) -> RespostaResumoSemanal:
    """Gera o resumo semanal sincronizado entre áreas consentidas, sem persistência (RNF05)."""
    inicio_total = time.perf_counter()
    marcas = (
        EXIGE_LLM.set(exigir_llm),
        EXTERNO_PERMITIDO.set(pedido.permitir_externo),
        LIMITE_EXTERNO.set({"atingido": False}),
        # RNF05 + issue #181: dados semanais do App nunca vão ao Langfuse, mesmo com compartilhar_texto=True.
        definir_texto_permitido(False),
    )
    try:
        with (
            estado_por_mensagem(exigir_llm),
            atributos_do_trace(
                trace_name="resumo_semanal",
                tags=["resumo_semanal"],
                user_id=_id_anonimo(usuario_id),
            ),
            ocultar_contexto_app(pedido),
            observacao("resumo_semanal") as raiz,
        ):
            resp = _gerar_resumo_interno(
                pedido, usuario_id, llm, agentes, fatos_store,
                memoria_padrao, prazo_fatos_dias, relogio, inicio_total,
                exigir_llm=exigir_llm, em_paralelo=em_paralelo,
            )
            raiz.update(
                metadata={
                    "modo_sincronizacao": resp.modo_sincronizacao,
                    "poucos_dados": resp.poucos_dados,
                    "areas": list(resp.por_area.keys()),
                    "n_sugestoes": len(resp.sugestoes),
                    "tempos": resp.tempos,
                }
            )
            return resp
    finally:
        restaurar_texto_permitido(marcas[3])
        LIMITE_EXTERNO.reset(marcas[2])
        EXTERNO_PERMITIDO.reset(marcas[1])
        EXIGE_LLM.reset(marcas[0])


def _gerar_resumo_interno(
    pedido: PedidoResumoSemanal,
    usuario_id: str,
    llm: Optional[LLMJson],
    agentes: Optional[Mapping[str, Any]],
    fatos_store: Any,
    memoria_padrao: str,
    prazo_fatos_dias: int,
    relogio: Callable[[], datetime],
    inicio_total: float,
    exigir_llm: bool = True,
    em_paralelo: bool = AGENTES_EM_PARALELO,
) -> RespostaResumoSemanal:
    areas_ativas = _areas_consentidas(pedido)
    dias_efetivos = _dias_efetivos(pedido, areas_ativas)
    periodo_resp = PeriodoResumoSemanal(
        inicio=pedido.periodo.inicio,
        fim=pedido.periodo.fim,
        dias_registrados=dias_efetivos,
    )
    poucos_dados = dias_efetivos < RESUMO_MIN_DIAS_PADRAO
    tom = pedido.tom or "acolhedor"

    if not areas_ativas:
        return RespostaResumoSemanal(
            texto="Nenhuma área com consentimento ativo foi selecionada para o resumo semanal.",
            por_area={},
            sugestoes=[],
            fatos_usados=[],
            periodo=periodo_resp,
            poucos_dados=True,
            citacoes=[],
            modo_sincronizacao="sem_areas",
            tempos={"total": round(time.perf_counter() - inicio_total, 3)},
        )

    fatos = _filtrar_fatos_consentidos(
        usuario_id, areas_ativas, fatos_store, memoria_padrao, prazo_fatos_dias, relogio,
    )
    fatos_por_area = {a: _fatos_da_area(a, fatos) for a in areas_ativas}
    entregues = [f for f in fatos if any(f in da_area for da_area in fatos_por_area.values())]

    por_area_bruto: Dict[str, Tuple[ResumoDeArea, List[RetrievedChunk]]] = {}
    todas_sugestoes: List[Dict[str, str]] = []
    todos_registros_base: List[str] = []

    if poucos_dados:
        for area in areas_ativas:
            registros, estimativas = _dados_deterministas_area(pedido, area)
            todos_registros_base.extend(registros + estimativas)
            texto_area = " ".join(registros + estimativas)
            por_area_bruto[area] = (
                ResumoDeArea(
                    area=area,  # type: ignore[arg-type]
                    texto=texto_area,
                    registros=registros,
                    estimativas=estimativas,
                    citacoes=[],
                ),
                [],
            )
        bruto = _chamar_llm_ou_503(
            llm,
            SISTEMA_RESUMO_POUCOS_DADOS,
            json.dumps({
                "tom": tom,
                "dias_registrados": dias_efetivos,
                "registros_por_area": {a: r[0].texto for a, r in por_area_bruto.items()},
            }, ensure_ascii=False),
            pedido.permitir_externo,
            exigir_llm=exigir_llm,
        ) or {}
        frases_llm = [
            " ".join(str(f or "").split())
            for f in (bruto.get("frases") or [])
            if str(f or "").strip()
            and not contem_causalidade(str(f))
            and not frase_prescritiva(str(f))
            and not has_prompt_injection(str(f))
            and numeros_preservados(str(f), " ".join(todos_registros_base))
        ]
        sugestoes_validas = validar_sugestoes_resumo(bruto.get("sugestoes"), areas_ativas, RESUMO_MAX_SUGESTOES)
        if not sugestoes_validas:
            sugestoes_validas = _sugestoes_padrao(areas_ativas, poucos_dados=True)
        corpo = " ".join(frases_llm).strip()
        if corpo and ("3 dias" in corpo or "poucos" in corpo.lower()):
            texto_final = corpo
        else:
            texto_final = f"{AVISO_POUCOS_DADOS} {corpo}".strip() if corpo else AVISO_POUCOS_DADOS
        texto_final = filtrar_frases_causais(texto_final) or AVISO_POUCOS_DADOS
        return RespostaResumoSemanal(
            texto=texto_final,
            por_area={a: r[0] for a, r in por_area_bruto.items()},
            sugestoes=[SugestaoSemanal(**s) for s in sugestoes_validas[:RESUMO_MAX_SUGESTOES]],
            fatos_usados=[],  # com poucos dados, nenhum fato vai ao LLM
            periodo=periodo_resp,
            poucos_dados=True,
            citacoes=[],
            modo_sincronizacao="poucos_dados",
            tempos={"total": round(time.perf_counter() - inicio_total, 3)},
        )

    def _processar_area(area: str) -> Tuple[str, List[str], List[str], List[RetrievedChunk], str, List[Dict[str, str]]]:
        registros, estimativas = _dados_deterministas_area(pedido, area)
        trechos = _trechos_para_area(agentes, area)
        if llm is not None and fatos_por_area[area]:
            fatos_store.registrar_entregas(usuario_id, CONVERSA_DO_RESUMO, area, fatos_por_area[area], relogio())
        texto_area, sugs_area = _descrever_area(
            area, registros, estimativas, trechos, fatos_por_area[area],
            tom, llm, pedido.permitir_externo, exigir_llm=exigir_llm,
        )
        return area, registros, estimativas, trechos, texto_area, sugs_area

    if em_paralelo and len(areas_ativas) > 1:
        with ThreadPoolExecutor(max_workers=len(areas_ativas)) as executor:
            futuros = [executor.submit(contextvars.copy_context().run, _processar_area, area) for area in areas_ativas]
            processadas = [f.result() for f in futuros]
    else:
        processadas = [_processar_area(area) for area in areas_ativas]

    for area, registros, estimativas, trechos, texto_area, sugs_area in processadas:
        todos_registros_base.extend(registros + estimativas)
        todas_sugestoes.extend(sugs_area)
        por_area_bruto[area] = (
            ResumoDeArea(
                area=area,  # type: ignore[arg-type]
                texto=texto_area,
                registros=registros,
                estimativas=estimativas,
                citacoes=[],
            ),
            trechos,
        )

    respostas_sinc = [
        RespostaDeArea(area=area, texto=resumo.texto, trechos=trechos)
        for area, (resumo, trechos) in por_area_bruto.items()
    ]
    base_registros = " ".join(todos_registros_base)

    if len(respostas_sinc) == 1:
        unica_area, (unica_resumo, unicos_trechos) = next(iter(por_area_bruto.items()))
        texto_final, citacoes_finais = _finalizar_citacoes(unica_resumo.texto, unicos_trechos)
        texto_final = filtrar_frases_causais(texto_final)
        if not texto_final:
            texto_final = " ".join(unica_resumo.registros + unica_resumo.estimativas)
            citacoes_finais = []
        por_area_final = {
            unica_area: ResumoDeArea(
                area=unica_resumo.area,
                texto=texto_final,
                registros=unica_resumo.registros,
                estimativas=unica_resumo.estimativas,
                citacoes=citacoes_finais,
            )
        }
        sugestoes_finais = validar_sugestoes_resumo(todas_sugestoes, areas_ativas, RESUMO_MAX_SUGESTOES)
        if not sugestoes_finais:
            sugestoes_finais = _sugestoes_padrao(areas_ativas, poucos_dados=False)
        return RespostaResumoSemanal(
            texto=texto_final,
            por_area=por_area_final,
            sugestoes=[SugestaoSemanal(**s) for s in sugestoes_finais],
            fatos_usados=[f.como_dict() for f in entregues],
            periodo=periodo_resp,
            poucos_dados=False,
            citacoes=citacoes_finais,
            modo_sincronizacao="area_unica",
            tempos={"total": round(time.perf_counter() - inicio_total, 3)},
        )

    sinc = sincronizar_resumo_semanal(
        respostas_sinc,
        base_registros,
        [mascarar_dados_pessoais(f.texto) for f in entregues],
        tom,
        llm,
    )
    texto_sinc, citacoes_finais = _finalizar_citacoes(sinc.texto, sinc.trechos)
    texto_sinc = filtrar_frases_causais(texto_sinc)
    if not texto_sinc:
        fallback = _lado_a_lado(respostas_sinc, "fallback_causalidade")
        texto_sinc, citacoes_finais = _finalizar_citacoes(fallback.texto, fallback.trechos)
        texto_sinc = filtrar_frases_causais(texto_sinc)
        if not texto_sinc:
            texto_sinc = "\n\n".join(
                f"**{NOMES_DAS_AREAS.get(a, a)}**\n{' '.join(r.registros + r.estimativas)}"
                for a, (r, _) in por_area_bruto.items()
            )
            citacoes_finais = []

    tem_estimativa = any(r.estimativas for r, _ in por_area_bruto.values())
    if tem_estimativa and "estimativa" not in texto_sinc.lower():
        todas_est = [e for r, _ in por_area_bruto.values() for e in r.estimativas]
        texto_sinc = f"{texto_sinc}\n\nEstimativas separadas dos registros: {' '.join(todas_est)}"

    por_area_final: Dict[str, ResumoDeArea] = {}
    for area, (resumo, trechos) in por_area_bruto.items():
        texto_a, cits_a = _finalizar_citacoes(resumo.texto, trechos)
        texto_a = filtrar_frases_causais(texto_a) or " ".join(resumo.registros + resumo.estimativas)
        por_area_final[area] = ResumoDeArea(
            area=resumo.area,
            texto=texto_a,
            registros=resumo.registros,
            estimativas=resumo.estimativas,
            citacoes=cits_a,
        )

    sugestoes_finais = validar_sugestoes_resumo(
        list(sinc.sugestoes) + todas_sugestoes,
        areas_ativas,
        RESUMO_MAX_SUGESTOES,
    )
    if not sugestoes_finais:
        sugestoes_finais = _sugestoes_padrao(areas_ativas, poucos_dados=False)

    return RespostaResumoSemanal(
        texto=texto_sinc,
        por_area=por_area_final,
        sugestoes=[SugestaoSemanal(**s) for s in sugestoes_finais],
        fatos_usados=[f.como_dict() for f in entregues],
        periodo=periodo_resp,
        poucos_dados=False,
        citacoes=citacoes_finais,
        modo_sincronizacao=sinc.modo,
        tempos={"total": round(time.perf_counter() - inicio_total, 3)},
    )
