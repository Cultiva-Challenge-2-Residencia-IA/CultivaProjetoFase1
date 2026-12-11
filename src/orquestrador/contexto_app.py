"""Esquema e projeção por área do Contexto do App (issue #179, adendo ao ADR 0005).

O Contexto do App é efêmero: entra no pedido do /chat, passa pelo Projetor de contexto isolado por
área (RF-IA09) e não é gravado no SQLite, nos logs nem no Langfuse (RNF05).
"""

from typing import Any, Dict, List, Literal, Mapping, Optional, Tuple

from pydantic import BaseModel, Field, field_validator

from src.config import CONTEXTO_MAX_AGENDA, CONTEXTO_MAX_ITENS, CONTEXTO_MAX_TEXTO
from src.guardrails.injection import has_prompt_injection
from src.orquestrador.roteamento import AREA_ESTUDOS, AREA_NUTRICAO, AREA_SAUDE_FISICA


def _validar_lista_de_textos(valores: List[str]) -> List[str]:
    """Garante que cada item de uma lista respeita o limite de tamanho configurado."""
    limpos: List[str] = []
    for item in valores:
        texto = item.strip()
        if not texto:
            continue
        if len(texto) > CONTEXTO_MAX_TEXTO:
            raise ValueError(f"Item excede o limite de {CONTEXTO_MAX_TEXTO} caracteres.")
        limpos.append(texto)
    return limpos


class ContextoCheckin(BaseModel):
    """Resumo do check-in diário enviado pelo App."""

    humor: Optional[str] = Field(default=None, max_length=CONTEXTO_MAX_TEXTO)
    energia: Optional[str] = Field(default=None, max_length=CONTEXTO_MAX_TEXTO)
    estresse: Optional[str] = Field(default=None, max_length=CONTEXTO_MAX_TEXTO)
    agua: Optional[str] = Field(default=None, max_length=CONTEXTO_MAX_TEXTO)
    atividade: Optional[str] = Field(default=None, max_length=CONTEXTO_MAX_TEXTO)
    prioridade: Optional[str] = Field(default=None, max_length=CONTEXTO_MAX_TEXTO)
    # Compromissos de hoje da Agenda do App, no consentimento do check-in (decisão de 11/12/2026).
    agenda: List[str] = Field(default_factory=list, max_length=CONTEXTO_MAX_ITENS)

    # Compromissos de amanhã até 30 dias à frente, como `AAAA-MM-DD HH:MM título` (decisão de 11/12/2026).
    agenda_mes: List[str] = Field(default_factory=list, max_length=CONTEXTO_MAX_AGENDA)

    @field_validator("agenda", "agenda_mes")
    @classmethod
    def _validar_agenda(cls, valores: List[str]) -> List[str]:
        return _validar_lista_de_textos(valores)


class RefeicaoDoPlano(BaseModel):
    """Refeição do plano alimentar ativo no App."""

    id: str = Field(..., min_length=1, max_length=CONTEXTO_MAX_TEXTO)
    nome: str = Field(..., min_length=1, max_length=CONTEXTO_MAX_TEXTO)


class ContextoNutricao(BaseModel):
    """Recorte de Nutrição do dia no App."""

    refeicoes: List[RefeicaoDoPlano] = Field(default_factory=list, max_length=CONTEXTO_MAX_ITENS)
    registros: List[str] = Field(default_factory=list, max_length=CONTEXTO_MAX_ITENS)

    @field_validator("registros")
    @classmethod
    def _validar_registros(cls, valores: List[str]) -> List[str]:
        return _validar_lista_de_textos(valores)


class ContextoTreino(BaseModel):
    """Recorte de Saúde Física (treino ativo e progresso) no App."""

    treino_ativo: Optional[str] = Field(default=None, max_length=CONTEXTO_MAX_TEXTO)
    progresso: Optional[str] = Field(default=None, max_length=CONTEXTO_MAX_TEXTO)


class ContextoEstudos(BaseModel):
    """Recorte de Estudos no App."""

    materias: List[str] = Field(default_factory=list, max_length=CONTEXTO_MAX_ITENS)
    tarefas_proximas: List[str] = Field(default_factory=list, max_length=CONTEXTO_MAX_ITENS)

    @field_validator("materias", "tarefas_proximas")
    @classmethod
    def _validar_listas(cls, valores: List[str]) -> List[str]:
        return _validar_lista_de_textos(valores)


class ContextoDoApp(BaseModel):
    """Contexto efêmero opcional enviado no pedido de chat pelo App."""

    checkin: Optional[ContextoCheckin] = None
    nutricao: Optional[ContextoNutricao] = None
    treino: Optional[ContextoTreino] = None
    estudos: Optional[ContextoEstudos] = None
    data_local: Optional[str] = Field(default=None, max_length=CONTEXTO_MAX_TEXTO)
    # Hora local do aparelho (HH:MM) no momento do pedido; serve para não propor horário que já passou.
    hora_local: Optional[str] = Field(default=None, max_length=CONTEXTO_MAX_TEXTO)
    tom: Optional[Literal["acolhedor", "direto"]] = None


# Mapeamento declarativo por área (RF-IA09): cada agente recebe apenas o seu bloco e o subconjunto
# de campos do check-in que a área utiliza.
BLOCO_POR_AREA: Dict[str, str] = {
    AREA_NUTRICAO: "nutricao",
    AREA_SAUDE_FISICA: "treino",
    AREA_ESTUDOS: "estudos",
}

CHECKIN_POR_AREA: Dict[str, Tuple[str, ...]] = {
    AREA_NUTRICAO: ("humor", "energia", "estresse", "agua", "prioridade", "agenda", "agenda_mes"),
    AREA_SAUDE_FISICA: ("humor", "energia", "estresse", "agua", "atividade", "prioridade", "agenda", "agenda_mes"),
    AREA_ESTUDOS: ("humor", "energia", "estresse", "prioridade", "agenda", "agenda_mes"),
}


def _limpar_valor(valor: Any) -> Any:
    """Remove textos que acionam o portão de prompt injection (RNF04)."""
    if isinstance(valor, str):
        texto = valor.strip()
        if not texto or has_prompt_injection(texto):
            return None
        return texto
    if isinstance(valor, list):
        itens = []
        for item in valor:
            if isinstance(item, Mapping):
                nome = str(item.get("nome") or "").strip()
                item_id = str(item.get("id") or "").strip()
                if not nome or has_prompt_injection(nome) or has_prompt_injection(item_id):
                    continue
                itens.append({"id": item_id, "nome": nome})
            else:
                limpo = _limpar_valor(str(item))
                if limpo is not None:
                    itens.append(limpo)
        return itens
    return valor


def projetar_para_area(contexto: Optional[ContextoDoApp], area: str) -> Tuple[Dict[str, Any], List[str]]:
    """Devolve (dados_da_area, nomes_dos_campos_entregues) apenas para a área pedida.

    O `tom` não entra aqui: ele pertence apenas ao redator final. Campos com prompt injection são
    descartados antes de chegarem ao agente.
    """
    if contexto is None or area not in BLOCO_POR_AREA:
        return {}, []

    projetado: Dict[str, Any] = {}
    campos_entregues: List[str] = []

    if contexto.data_local is not None:
        data_limpa = _limpar_valor(contexto.data_local)
        if data_limpa is not None:
            projetado["data_local"] = data_limpa
            campos_entregues.append("data_local")

    if contexto.hora_local is not None:
        hora_limpa = _limpar_valor(contexto.hora_local)
        if hora_limpa is not None:
            projetado["hora_local"] = hora_limpa
            campos_entregues.append("hora_local")

    if contexto.checkin is not None:
        checkin_area: Dict[str, Any] = {}
        for campo in CHECKIN_POR_AREA.get(area, ()):
            valor = getattr(contexto.checkin, campo, None)
            limpo = _limpar_valor(valor) if valor is not None else None
            if limpo:
                checkin_area[campo] = limpo
                campos_entregues.append(f"checkin.{campo}")
        if checkin_area:
            projetado["checkin"] = checkin_area

    nome_bloco = BLOCO_POR_AREA[area]
    bloco = getattr(contexto, nome_bloco, None)
    if bloco is not None:
        dados_bloco = bloco.model_dump(exclude_none=True)
        dados_limpos: Dict[str, Any] = {}
        for k, v in dados_bloco.items():
            if v in (None, [], ""):
                continue
            limpo = _limpar_valor(v)
            if limpo not in (None, [], ""):
                dados_limpos[k] = limpo
                campos_entregues.append(f"{nome_bloco}.{k}")
        if dados_limpos:
            projetado[nome_bloco] = dados_limpos

    return projetado, campos_entregues


def _linhas_formatadas(contexto_area: Optional[Mapping[str, Any]]) -> List[Tuple[str, str]]:
    if not contexto_area:
        return []
    linhas: List[Tuple[str, str]] = []
    for secao, conteudo in contexto_area.items():
        if isinstance(conteudo, str) and conteudo.strip():
            linha = f"- [Registro do Usuário no App] {secao}: {conteudo}"
            linhas.append((linha, f"contexto.{secao}"))
            continue
        if not isinstance(conteudo, Mapping):
            continue
        for chave, valor in conteudo.items():
            if isinstance(valor, list):
                itens = []
                for item in valor:
                    if isinstance(item, Mapping):
                        itens.append(str(item.get("nome") or item.get("id") or item))
                    else:
                        itens.append(str(item))
                if itens:
                    linha = f"- [Registro do Usuário no App] {secao}.{chave}: {', '.join(itens)}"
                    linhas.append((linha, f"contexto.{secao}.{chave}"))
            elif valor is not None and str(valor).strip():
                linha = f"- [Registro do Usuário no App] {secao}.{chave}: {valor}"
                linhas.append((linha, f"contexto.{secao}.{chave}"))
    return linhas


def formatar_contexto_para_prompt(contexto_area: Optional[Mapping[str, Any]]) -> str:
    """Formata o contexto projetado da área para o prompt do agente, marcando como registro do Usuário."""
    return "\n".join(linha for linha, _ in _linhas_formatadas(contexto_area))


def itens_para_ocultar(contexto_area: Optional[Mapping[str, Any]]) -> List[Tuple[str, str]]:
    """Pares (texto, categoria) para `ocultar_fatos`, evitando vazamento no Langfuse (RNF05)."""
    pares: List[Tuple[str, str]] = []
    for linha, cat in _linhas_formatadas(contexto_area):
        pares.append((linha, cat))
    if not contexto_area:
        return pares
    for secao, conteudo in contexto_area.items():
        if isinstance(conteudo, str) and conteudo.strip():
            pares.append((conteudo, f"contexto.{secao}"))
        elif isinstance(conteudo, Mapping):
            for chave, valor in conteudo.items():
                cat = f"contexto.{secao}.{chave}"
                if isinstance(valor, list):
                    for item in valor:
                        texto = str(item.get("nome") if isinstance(item, Mapping) else item)
                        if texto.strip():
                            pares.append((texto, cat))
                elif valor is not None and str(valor).strip():
                    pares.append((str(valor), cat))
    return pares
