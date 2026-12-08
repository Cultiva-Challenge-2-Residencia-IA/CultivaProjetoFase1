"""Esquema e projeção por área do Contexto do App (issue #179, adendo ao ADR 0005).

O Contexto do App é efêmero: entra no pedido do /chat, passa pelo Projetor de contexto isolado por
área (RF-IA09) e não é gravado no SQLite, nos logs nem no Langfuse (RNF05).
"""

from typing import Any, Dict, List, Literal, Mapping, Optional, Tuple

from pydantic import BaseModel, Field, field_validator

from src.config import CONTEXTO_MAX_ITENS, CONTEXTO_MAX_TEXTO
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
    tom: Optional[Literal["acolhedor", "direto"]] = None


# Mapeamento declarativo por área (RF-IA09): cada agente recebe apenas o seu bloco e o subconjunto
# de campos do check-in que a área utiliza.
BLOCO_POR_AREA: Dict[str, str] = {
    AREA_NUTRICAO: "nutricao",
    AREA_SAUDE_FISICA: "treino",
    AREA_ESTUDOS: "estudos",
}

CHECKIN_POR_AREA: Dict[str, Tuple[str, ...]] = {
    AREA_NUTRICAO: ("humor", "energia", "estresse", "agua", "prioridade"),
    AREA_SAUDE_FISICA: ("humor", "energia", "estresse", "agua", "atividade", "prioridade"),
    AREA_ESTUDOS: ("humor", "energia", "estresse", "prioridade"),
}


def projetar_para_area(contexto: Optional[ContextoDoApp], area: str) -> Tuple[Dict[str, Any], List[str]]:
    """Devolve (dados_da_area, nomes_dos_campos_entregues) apenas para a área pedida.

    O `tom` não entra aqui: ele pertence apenas ao redator final.
    """
    if contexto is None or area not in BLOCO_POR_AREA:
        return {}, []

    projetado: Dict[str, Any] = {}
    campos_entregues: List[str] = []

    if contexto.checkin is not None:
        checkin_area: Dict[str, str] = {}
        for campo in CHECKIN_POR_AREA.get(area, ()):
            valor = getattr(contexto.checkin, campo, None)
            if valor is not None and valor.strip():
                checkin_area[campo] = valor.strip()
                campos_entregues.append(f"checkin.{campo}")
        if checkin_area:
            projetado["checkin"] = checkin_area

    nome_bloco = BLOCO_POR_AREA[area]
    bloco = getattr(contexto, nome_bloco, None)
    if bloco is not None:
        dados_bloco = bloco.model_dump(exclude_none=True)
        # Remove listas vazias para não poluir o prompt nem registrar entrega vazia.
        dados_limpos = {k: v for k, v in dados_bloco.items() if v not in (None, [], "")}
        if dados_limpos:
            projetado[nome_bloco] = dados_limpos
            for campo in dados_limpos:
                campos_entregues.append(f"{nome_bloco}.{campo}")

    return projetado, campos_entregues


def formatar_contexto_para_prompt(contexto_area: Optional[Mapping[str, Any]]) -> str:
    """Formata o contexto projetado da área para o prompt do agente, marcando como registro do Usuário."""
    if not contexto_area:
        return ""
    linhas: List[str] = []
    for secao, conteudo in contexto_area.items():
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
                    linhas.append(f"- [Registro do Usuário no App] {secao}.{chave}: {', '.join(itens)}")
            elif valor is not None and str(valor).strip():
                linhas.append(f"- [Registro do Usuário no App] {secao}.{chave}: {valor}")
    return "\n".join(linhas)
