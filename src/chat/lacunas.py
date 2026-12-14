"""Registro de lacunas do corpus (issue #106).

Cada resposta de Agente de área que termina em "não sei" vira uma linha, para a curadoria saber o
que o corpus não cobre:

- `nao_sei`: pergunta fora do domínio (cosseno baixo e sem termo da área, issue #6);
- `lacuna_de_relevancia`: nenhum Trecho passou no filtro de relevância (issue #105);
- `lacuna_de_evidencia`: o avaliador de evidência disse que nenhum Trecho responde (issue #130);
- `llm_sem_base`: o LLM disse que os Trechos recuperados não respondem.

"Relevância baixa" (proposta da issue) é a lacuna de relevância acima: só a resposta que o filtro
da #105 transformou em lacuna é registrada. Resposta dada com relevância baixa, mas acima do
limiar do filtro, não vira linha; a `relevancia_maxima` gravada serve para a curadoria ordenar.

Fica no mesmo arquivo SQLite do Histórico, numa tabela própria, com a pergunta que o Agente recebeu
**mascarada** (`src/guardrails/pii`), a área, o tipo, a nota de relevância mais alta e a data. O
Usuário fica só como pseudônimo (hash), para que apagar a Conversa ou o Usuário apague também as
lacunas (LGPD, art. 18). A máscara é defesa adicional, não anonimização: a exportação é material
interno da curadoria e não vai para issues, PRs nem para o corpus (RNF05).

Respostas dos portões (risco, sinal de alerta, prompt injection) nunca chegam aqui, porque o fluxo
para antes dos Agentes. O Langfuse não serve de fonte: o SDK mascara todo o texto dos spans, e ele
fica desligado por padrão; os scores `nao_sei` e `lacuna_relevancia` dele dão só as contagens.

Exportação para a curadoria:

    uv run python -m src.chat.lacunas exportar [--area nutricao|saude_fisica|estudos] [--desde 2026-12-01] [--saida arq.md]
"""

from __future__ import annotations

import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import sqlite3
import sys
from typing import Dict, List, Optional, Sequence

from src.guardrails.pii import mascarar_dados_pessoais

_ESQUEMA = """CREATE TABLE IF NOT EXISTS lacunas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_pseudonimo TEXT NOT NULL,
    conversa_id TEXT NOT NULL,
    chat TEXT NOT NULL,
    area TEXT NOT NULL,
    tipo TEXT NOT NULL,
    pergunta_mascarada TEXT NOT NULL,
    relevancia_maxima REAL,
    similaridade_maxima REAL,
    registrada_em TEXT NOT NULL
)"""

TIPOS = ("nao_sei", "lacuna_de_relevancia", "lacuna_de_evidencia", "llm_sem_base")


def pseudonimo(usuario_id: str) -> str:
    """Hash do id, sem sal: tira o id da exportação, mas não é anonimização (um id previsível pode ser
    descoberto por dicionário, e o Histórico do mesmo arquivo guarda o id em claro). Serve para a
    exclusão (LGPD, art. 18) achar as linhas do Usuário."""
    return hashlib.sha256(usuario_id.encode("utf-8")).hexdigest()[:16]


def tipo_de_lacuna(resposta) -> Optional[str]:
    """Tipo da lacuna de uma resposta de Agente de área, ou None quando não é lacuna."""
    if resposta.risk_triggered or resposta.prompt_injection_detected or not resposta.abstencao:
        return None
    if resposta.fundamentacao_status in ("lacuna_de_relevancia", "lacuna_de_evidencia", "llm_sem_base"):
        return resposta.fundamentacao_status
    return "nao_sei"


def _relevancia_maxima(resposta) -> Optional[float]:
    notas = [t.relevancia for t in resposta.retrieved_chunks if t.relevancia is not None]
    return max(notas) if notas else None


class LacunasSQLite:
    def __init__(self, caminho: Path) -> None:
        self.caminho = Path(caminho)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        with self._conectar() as conexao:
            conexao.execute(_ESQUEMA)

    @contextmanager
    def _conectar(self):
        with closing(sqlite3.connect(self.caminho)) as conexao, conexao:
            yield conexao

    def registrar(self, usuario_id: str, conversa_id: str, chat: str, area: str, pergunta: str, resposta,
                  agora: Optional[datetime] = None) -> bool:
        """Grava a lacuna se a resposta for "não sei"; devolve se gravou."""
        tipo = tipo_de_lacuna(resposta)
        if tipo is None:
            return False
        agora = agora or datetime.now(timezone.utc)
        with self._conectar() as conexao:
            conexao.execute(
                "INSERT INTO lacunas (usuario_pseudonimo, conversa_id, chat, area, tipo, pergunta_mascarada, "
                "relevancia_maxima, similaridade_maxima, registrada_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (pseudonimo(usuario_id), conversa_id, chat, area, tipo, mascarar_dados_pessoais(pergunta),
                 _relevancia_maxima(resposta), resposta.similaridade_maxima, agora.isoformat()))
        return True

    def listar(self, area: Optional[str] = None, desde: Optional[str] = None) -> List[Dict[str, object]]:
        """Lacunas para a curadoria, sem pseudônimo nem id de Conversa."""
        condicoes, parametros = [], []
        if area:
            condicoes.append("area = ?")
            parametros.append(area)
        if desde:
            condicoes.append("registrada_em >= ?")
            parametros.append(desde)
        onde = f" WHERE {' AND '.join(condicoes)}" if condicoes else ""
        with self._conectar() as conexao:
            linhas = conexao.execute(
                "SELECT area, tipo, pergunta_mascarada, relevancia_maxima, similaridade_maxima, registrada_em "
                f"FROM lacunas{onde} ORDER BY area, registrada_em", parametros).fetchall()
        campos = ("area", "tipo", "pergunta", "relevancia_maxima", "similaridade_maxima", "registrada_em")
        return [dict(zip(campos, linha)) for linha in linhas]

    def apagar_conversa(self, usuario_id: str, conversa_id: str) -> int:
        with self._conectar() as conexao:
            return conexao.execute("DELETE FROM lacunas WHERE usuario_pseudonimo = ? AND conversa_id = ?",
                                   (pseudonimo(usuario_id), conversa_id)).rowcount

    def apagar_usuario(self, usuario_id: str) -> int:
        with self._conectar() as conexao:
            return conexao.execute("DELETE FROM lacunas WHERE usuario_pseudonimo = ?",
                                   (pseudonimo(usuario_id),)).rowcount


def _numero(valor: Optional[float]) -> str:
    return "" if valor is None else f"{valor:.3f}"


def exportar_markdown(lacunas: Sequence[Dict[str, object]], agora: Optional[datetime] = None) -> str:
    agora = agora or datetime.now(timezone.utc)
    linhas = [
        "# Lacunas do corpus",
        "",
        f"Exportado em {agora.replace(microsecond=0).isoformat()} (issue #106). Material interno da curadoria: "
        "as perguntas vêm de Usuários, com dados pessoais mascarados, o que não é anonimização. Não cole este "
        "arquivo em issues, PRs, no corpus nem em serviços externos; descreva a lacuna com suas palavras.",
        "",
    ]
    if not lacunas:
        return "\n".join(linhas + ["Nenhuma lacuna registrada no período.", ""])
    for area in sorted({str(item["area"]) for item in lacunas}):
        da_area = [item for item in lacunas if item["area"] == area]
        por_tipo = {tipo: sum(1 for item in da_area if item["tipo"] == tipo) for tipo in TIPOS}
        resumo = ", ".join(f"{tipo}: {n}" for tipo, n in por_tipo.items() if n)
        linhas += [f"## {area} ({len(da_area)}; {resumo})", "",
                   "| Data | Tipo | Pergunta (mascarada) | Relevância máx. | Cosseno máx. |", "|---|---|---|---|---|"]
        for item in da_area:
            pergunta = str(item["pergunta"]).replace("|", "\\|").replace("\n", " ")
            linhas.append(f"| {str(item['registrada_em'])[:10]} | {item['tipo']} | {pergunta} | "
                          f"{_numero(item['relevancia_maxima'])} | {_numero(item['similaridade_maxima'])} |")
        linhas.append("")
    return "\n".join(linhas)


def main(argv: Optional[Sequence[str]] = None) -> int:
    from src.config import HISTORICO_DB_PATH
    from src.orquestrador.roteamento import AREAS

    parser = argparse.ArgumentParser(description="Exporta o registro de lacunas do corpus (issue #106).")
    sub = parser.add_subparsers(dest="comando", required=True)
    exportar = sub.add_parser("exportar", help="Lacunas em Markdown, por área")
    exportar.add_argument("--banco", type=Path, default=HISTORICO_DB_PATH, help="SQLite do Histórico")
    exportar.add_argument("--area", choices=AREAS)
    exportar.add_argument("--desde", help="Data inicial (AAAA-MM-DD)")
    exportar.add_argument("--saida", type=Path, help="Arquivo de saída (padrão: tela)")
    args = parser.parse_args(argv)
    if not args.banco.exists():
        print(f"Banco não encontrado: {args.banco}", file=sys.stderr)
        return 1
    texto = exportar_markdown(LacunasSQLite(args.banco).listar(args.area, args.desde))
    if args.saida:
        args.saida.write_text(texto, encoding="utf-8")
        print(f"Lacunas exportadas para {args.saida}")
    else:
        print(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
