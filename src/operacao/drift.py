"""Detecção de drift de um RAG com LLM, a partir das métricas de produção do Langfuse (relatório semanal).

Num RAG não há pesos para retreinar nem distribuição de atributos de um modelo clássico; o que muda é o que chega,
o que a busca devolve e o que o provedor do LLM faz. Compara a semana atual com as quatro semanas anteriores:

- perguntas: distribuição dos chats por área e dos tipos de resposta (PSI);
- busca: relevância do melhor Trecho (`relevancia_top1`) e taxas de lacuna de relevância e de evidência;
- respostas: taxas de síntese extrativa, "não sei", citação válida e risco acionado;
- provedor: tokens por chamada e p95 de cada modelo (mudança sem aviso do provedor ou do modelo).

Só usa agregados do Langfuse, sem texto de conversa (o texto das perguntas não sai da VPS sem consentimento). Drift
do conhecimento (fontes desatualizadas) e qualidade por modelo medida na régua não saem daqui: ver
docs/operacao.md. Uso:

    python -m src.operacao.drift [--dias 7] [--referencia 28]
"""

import argparse
import math
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.operacao.langfuse_metricas import ClienteLangfuse, ErroLangfuse, Janela, coletar
from src.operacao.limites import CAMINHO_PADRAO, carregar_config
from src.operacao.telegram import enviar

TAXAS = ("sintese_extrativa", "nao_sei", "citacoes_validas", "lacuna_relevancia", "lacuna_evidencia",
         "risco_acionado")


@dataclass
class Achado:
    gravidade: str  # "alerta", "atencao" ou "info"
    texto: str


def psi(referencia: Dict[str, int], atual: Dict[str, int], piso: float = 1e-3) -> float:
    """Population Stability Index entre duas distribuições de contagens (categorias ausentes valem `piso`)."""
    total_ref, total_atual = sum(referencia.values()), sum(atual.values())
    if not total_ref or not total_atual:
        return 0.0
    soma = 0.0
    for chave in set(referencia) | set(atual):
        p = max(referencia.get(chave, 0) / total_ref, piso)
        q = max(atual.get(chave, 0) / total_atual, piso)
        soma += (q - p) * math.log(q / p)
    return soma


def _gravidade_psi(valor: float, cfg: Dict[str, Any]) -> Optional[str]:
    if valor >= cfg["psi_alerta"]:
        return "alerta"
    if valor >= cfg["psi_atencao"]:
        return "atencao"
    return None


def _variacao_relativa(referencia: float, atual: float) -> float:
    return (atual - referencia) / max(abs(referencia), 0.1)


def comparar(atual: Janela, referencia: Janela, cfg: Dict[str, Any]) -> List[Achado]:
    minima = int(cfg["amostra_minima"])
    if atual.chats < minima or referencia.chats < minima:
        return [Achado("info", f"Amostra insuficiente: {atual.chats} chats na semana atual e {referencia.chats} na "
                               f"referência (mínimo {minima} em cada). Nada foi comparado.")]
    achados: List[Achado] = []

    for rotulo, ref, cur in (("área do chat", referencia.areas, atual.areas),
                             ("tipo de resposta", referencia.tipos, atual.tipos)):
        valor = psi(ref, cur)
        gravidade = _gravidade_psi(valor, cfg)
        if gravidade:
            achados.append(Achado(gravidade, f"A distribuição por {rotulo} mudou (PSI {valor:.2f}): as perguntas "
                                             f"que chegam ou o caminho das respostas não são mais os da referência."))

    for nome in TAXAS:
        ref, cur = referencia.media(nome), atual.media(nome)
        if ref is None or cur is None:
            continue
        if abs(cur - ref) >= cfg["variacao_taxa"]:
            achados.append(Achado("alerta", f"A taxa de `{nome}` foi de {ref:.1%} para {cur:.1%} "
                                            f"({(cur - ref) * 100:+.1f} p.p.)."))

    ref, cur = referencia.media("relevancia_top1"), atual.media("relevancia_top1")
    if ref is not None and cur is not None and abs(_variacao_relativa(ref, cur)) >= cfg["variacao_relativa"]:
        achados.append(Achado("alerta", f"A relevância média do melhor Trecho (`relevancia_top1`) foi de {ref:.2f} "
                                        f"para {cur:.2f}: a busca está encontrando menos (ou mais) do que antes."))

    for modelo in sorted(set(atual.geracoes) | set(referencia.geracoes)):
        g_atual, g_ref = atual.geracoes.get(modelo), referencia.geracoes.get(modelo)
        if g_atual is None or g_ref is None:
            lado = "apareceu" if g_ref is None else "sumiu"
            achados.append(Achado("atencao", f"O modelo `{modelo}` {lado} em relação à referência."))
            continue
        if min(g_atual["n"], g_ref["n"]) < minima:
            continue
        for chave, rotulo in (("tokens_por_chamada", "tokens por chamada"), ("p95_s", "p95 de latência (s)")):
            variacao = _variacao_relativa(g_ref[chave], g_atual[chave])
            if abs(variacao) >= cfg["variacao_relativa"]:
                achados.append(Achado("alerta", f"`{modelo}`: {rotulo} foi de {g_ref[chave]:.1f} para "
                                                f"{g_atual[chave]:.1f} ({variacao:+.0%}). Pode ser mudança do "
                                                f"provedor ou do modelo; rode a régua para confirmar."))
    return achados


def relatorio(achados: List[Achado], atual: Janela, referencia: Janela) -> str:
    linhas = [
        f"### Drift: {atual.inicio:%d/%m} a {atual.fim:%d/%m} contra {referencia.inicio:%d/%m} a {referencia.fim:%d/%m}",
        "", f"Chats: {atual.chats} na semana atual, {referencia.chats} na referência.", ""]
    if not achados:
        linhas.append("Nenhuma mudança acima dos limites.")
    for gravidade in ("alerta", "atencao", "info"):
        for achado in (a for a in achados if a.gravidade == gravidade):
            linhas.append(f"- **{gravidade}**: {achado.texto}")
    return "\n".join(linhas) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    analise = argparse.ArgumentParser(description=__doc__)
    analise.add_argument("--config", type=Path, default=CAMINHO_PADRAO)
    analise.add_argument("--dias", type=int, default=None)
    analise.add_argument("--referencia", type=int, default=None)
    args = analise.parse_args(argv)

    cfg = carregar_config(args.config)["drift"]
    dias = args.dias or int(cfg["dias_atual"])
    dias_ref = args.referencia or int(cfg["dias_referencia"])
    agora = datetime.now(timezone.utc)
    try:
        cliente = ClienteLangfuse.do_ambiente()
        atual = coletar(cliente, agora - timedelta(days=dias), agora)
        referencia = coletar(cliente, agora - timedelta(days=dias + dias_ref), agora - timedelta(days=dias))
    except ErroLangfuse as erro:
        print(f"Erro ao ler o Langfuse: {erro}", file=sys.stderr)
        enviar(f"CULTIVA drift: não consegui ler as métricas do Langfuse ({erro})")
        return 1

    achados = comparar(atual, referencia, cfg)
    texto = relatorio(achados, atual, referencia)
    print(texto)
    destino = os.getenv("GITHUB_STEP_SUMMARY")
    if destino:
        with open(destino, "a", encoding="utf-8") as arquivo:
            arquivo.write(texto)
    enviar("CULTIVA drift (semanal)\n" + texto.replace("**", "").replace("`", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
