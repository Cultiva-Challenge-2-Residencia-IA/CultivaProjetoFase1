"""Fatos do Usuário e consentimento em SQLite local (issue #112, ADR 0005).

Fica no mesmo arquivo do Histórico, em tabelas próprias:

- `consentimentos`: se o Usuário aceitou a memória e, à parte, a condição de saúde (LGPD, art. 11);
- `fatos`: um fato por linha, com validade temporal (padrão do Zep). Um fato novo da mesma categoria
  encerra o anterior (`valido_ate`), que fica guardado para rastreabilidade (RNF08); fato sem
  atualização deixa de valer depois do prazo de expiração;
- `entregas`: cada fato entregue a um Agente de área, por Conversa (critério do RF-IA09).

Revogar o consentimento para a extração e o uso. Apagar um fato, uma Conversa ou o Usuário apaga de
verdade, inclusive os fatos encerrados e as entregas (LGPD, art. 18).
"""

from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
from typing import List, Optional, Sequence, Tuple

from src.config import FATOS_PRAZO_DIAS
from src.orquestrador.fatos import (CATEGORIA_CONDICAO_SAUDE, CATEGORIAS_COM_VARIOS_VALORES,
                                    MAX_CARACTERES_DO_FATO, ORIGEM_CHAT, ORIGEM_PERFIL, ORIGENS_FATO,
                                    FatoDoUsuario, area_do_fato)

_ESQUEMA = [
    """CREATE TABLE IF NOT EXISTS consentimentos (
        usuario_id TEXT PRIMARY KEY,
        memoria INTEGER NOT NULL,
        saude INTEGER NOT NULL,
        atualizado_em TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS fatos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id TEXT NOT NULL,
        conversa_id TEXT NOT NULL,
        categoria TEXT NOT NULL,
        area TEXT NOT NULL,
        texto TEXT NOT NULL,
        valido_desde TEXT NOT NULL,
        valido_ate TEXT,
        origem TEXT NOT NULL DEFAULT 'chat'
    )""",
    """CREATE TABLE IF NOT EXISTS entregas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id TEXT NOT NULL,
        conversa_id TEXT NOT NULL,
        fato_id INTEGER NOT NULL,
        area_do_agente TEXT NOT NULL,
        entregue_em TEXT NOT NULL
    )""",
]


class FatosSQLite:
    def __init__(self, caminho: Path) -> None:
        self.caminho = Path(caminho)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        with self._conectar() as conexao:
            for comando in _ESQUEMA:
                conexao.execute(comando)
            colunas = {linha[1] for linha in conexao.execute("PRAGMA table_info(fatos)").fetchall()}
            if "origem" not in colunas:
                conexao.execute("ALTER TABLE fatos ADD COLUMN origem TEXT NOT NULL DEFAULT 'chat'")

    @contextmanager
    def _conectar(self):
        with closing(sqlite3.connect(self.caminho)) as conexao, conexao:
            yield conexao

    # Consentimento ----------------------------------------------------------------------------

    def definir_consentimento(self, usuario_id: str, memoria: bool, saude: bool, agora: datetime) -> None:
        """Aceite da memória e, à parte, da condição de saúde. Saúde sem memória não vale."""
        with self._conectar() as conexao:
            conexao.execute(
                "INSERT INTO consentimentos (usuario_id, memoria, saude, atualizado_em) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(usuario_id) DO UPDATE SET memoria = excluded.memoria, saude = excluded.saude, "
                "atualizado_em = excluded.atualizado_em",
                (usuario_id, int(memoria), int(memoria and saude), agora.isoformat()))

    def consentimento(self, usuario_id: str) -> Optional[Tuple[bool, bool]]:
        """(memória, saúde) registrados, ou None quando o Usuário ainda não respondeu."""
        with self._conectar() as conexao:
            linha = conexao.execute("SELECT memoria, saude FROM consentimentos WHERE usuario_id = ?",
                                    (usuario_id,)).fetchone()
        return (bool(linha[0]), bool(linha[1])) if linha else None

    # Fatos ------------------------------------------------------------------------------------

    def registrar(self, usuario_id: str, conversa_id: str, categoria: str, texto: str,
                  agora: datetime, origem: str = ORIGEM_CHAT,
                  prazo_dias: int = FATOS_PRAZO_DIAS) -> None:
        """Grava o fato e encerra a validade do anterior da mesma categoria (nas categorias de vários
        valores, só do fato igual). Fato de `perfil` vigente (dentro do prazo) tem prioridade sobre
        fato de `chat` da mesma categoria."""
        area = area_do_fato(categoria)
        if area is None:
            raise ValueError(f"Categoria fora do esquema: {categoria!r}")
        if origem not in ORIGENS_FATO:
            raise ValueError(f"Origem de fato inválida: {origem!r}")
        texto = " ".join(texto.split())[:MAX_CARACTERES_DO_FATO]
        if not texto:
            return
        limite = (agora - timedelta(days=prazo_dias)).isoformat()
        with self._conectar() as conexao:
            if origem == ORIGEM_CHAT:
                if categoria in CATEGORIAS_COM_VARIOS_VALORES:
                    existe_perfil = conexao.execute(
                        "SELECT 1 FROM fatos WHERE usuario_id = ? AND categoria = ? AND origem = ? "
                        "AND valido_ate IS NULL AND valido_desde >= ? AND lower(texto) = lower(?)",
                        (usuario_id, categoria, ORIGEM_PERFIL, limite, texto)).fetchone()
                    if existe_perfil:
                        return
                else:
                    existe_perfil = conexao.execute(
                        "SELECT 1 FROM fatos WHERE usuario_id = ? AND categoria = ? AND origem = ? "
                        "AND valido_ate IS NULL AND valido_desde >= ?",
                        (usuario_id, categoria, ORIGEM_PERFIL, limite)).fetchone()
                    if existe_perfil:
                        return
            if categoria in CATEGORIAS_COM_VARIOS_VALORES:
                # Vários valores: só o mesmo fato repetido é renovado.
                conexao.execute(
                    "UPDATE fatos SET valido_ate = ? WHERE usuario_id = ? AND categoria = ? AND valido_ate IS NULL "
                    "AND lower(texto) = lower(?)", (agora.isoformat(), usuario_id, categoria, texto))
            else:
                conexao.execute(
                    "UPDATE fatos SET valido_ate = ? WHERE usuario_id = ? AND categoria = ? AND valido_ate IS NULL",
                    (agora.isoformat(), usuario_id, categoria))
            conexao.execute(
                "INSERT INTO fatos (usuario_id, conversa_id, categoria, area, texto, valido_desde, origem) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (usuario_id, conversa_id, categoria, area, texto, agora.isoformat(), origem))

    def definir_perfil(self, usuario_id: str, itens: Sequence[Tuple[str, str]],
                       agora: datetime, incluir_saude: bool,
                       categorias_limpar: Sequence[str] = ()) -> None:
        """Grava fatos do onboarding (`origem: perfil`), substituindo os anteriores das categorias enviadas
        e encerrando categorias explicitamente limpas (ex.: lista vazia `[]`)."""
        filtrados: List[Tuple[str, str, str]] = []
        for categoria, bruto in itens:
            area = area_do_fato(categoria)
            if area is None:
                raise ValueError(f"Categoria fora do esquema: {categoria!r}")
            if categoria == CATEGORIA_CONDICAO_SAUDE and not incluir_saude:
                continue
            texto = " ".join(str(bruto).split())[:MAX_CARACTERES_DO_FATO]
            if texto:
                filtrados.append((categoria, area, texto))
        limpar_validas = [
            c for c in categorias_limpar
            if area_do_fato(c) is not None and (incluir_saude or c != CATEGORIA_CONDICAO_SAUDE)
        ]
        categorias_afetadas = sorted({cat for cat, _, _ in filtrados} | set(limpar_validas))
        if not categorias_afetadas:
            return
        with self._conectar() as conexao:
            for categoria in categorias_afetadas:
                conexao.execute(
                    "UPDATE fatos SET valido_ate = ? WHERE usuario_id = ? AND categoria = ? AND valido_ate IS NULL",
                    (agora.isoformat(), usuario_id, categoria))
            if filtrados:
                conexao.executemany(
                    "INSERT INTO fatos (usuario_id, conversa_id, categoria, area, texto, valido_desde, origem) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [(usuario_id, "perfil", cat, area, texto, agora.isoformat(), ORIGEM_PERFIL)
                     for cat, area, texto in filtrados])

    def validos(self, usuario_id: str, agora: datetime, prazo_dias: int, incluir_saude: bool) -> List[FatoDoUsuario]:
        """Fatos em vigor e não expirados; sem o consentimento de saúde, a condição de saúde não entra."""
        limite = (agora - timedelta(days=prazo_dias)).isoformat()
        with self._conectar() as conexao:
            linhas = conexao.execute(
                "SELECT id, categoria, area, texto, conversa_id, valido_desde, origem FROM fatos "
                "WHERE usuario_id = ? AND valido_ate IS NULL AND valido_desde >= ? ORDER BY id",
                (usuario_id, limite)).fetchall()
        fatos = [FatoDoUsuario(*linha) for linha in linhas]
        return [f for f in fatos if incluir_saude or f.categoria != CATEGORIA_CONDICAO_SAUDE]

    def registrar_entregas(self, usuario_id: str, conversa_id: str, area_do_agente: str,
                           fatos: Sequence[FatoDoUsuario], agora: datetime) -> None:
        with self._conectar() as conexao:
            conexao.executemany(
                "INSERT INTO entregas (usuario_id, conversa_id, fato_id, area_do_agente, entregue_em) "
                "VALUES (?, ?, ?, ?, ?)",
                [(usuario_id, conversa_id, f.id, area_do_agente, agora.isoformat()) for f in fatos])

    def entregas(self, usuario_id: str) -> List[Tuple[int, str, str]]:
        """(fato_id, área do agente, Conversa) de cada entrega, para auditoria do RF-IA09."""
        with self._conectar() as conexao:
            return conexao.execute(
                "SELECT fato_id, area_do_agente, conversa_id FROM entregas WHERE usuario_id = ? ORDER BY id",
                (usuario_id,)).fetchall()

    # Exclusão (LGPD, art. 18) -----------------------------------------------------------------

    def apagar_fato(self, usuario_id: str, fato_id: int) -> int:
        with self._conectar() as conexao:
            conexao.execute("DELETE FROM entregas WHERE usuario_id = ? AND fato_id = ?", (usuario_id, fato_id))
            return conexao.execute("DELETE FROM fatos WHERE usuario_id = ? AND id = ?",
                                   (usuario_id, fato_id)).rowcount

    def apagar_conversa(self, usuario_id: str, conversa_id: str) -> int:
        with self._conectar() as conexao:
            conexao.execute("DELETE FROM entregas WHERE usuario_id = ? AND fato_id IN "
                            "(SELECT id FROM fatos WHERE usuario_id = ? AND conversa_id = ?)",
                            (usuario_id, usuario_id, conversa_id))
            conexao.execute("DELETE FROM entregas WHERE usuario_id = ? AND conversa_id = ?", (usuario_id, conversa_id))
            return conexao.execute("DELETE FROM fatos WHERE usuario_id = ? AND conversa_id = ?",
                                   (usuario_id, conversa_id)).rowcount

    def apagar_usuario(self, usuario_id: str) -> int:
        with self._conectar() as conexao:
            conexao.execute("DELETE FROM entregas WHERE usuario_id = ?", (usuario_id,))
            conexao.execute("DELETE FROM consentimentos WHERE usuario_id = ?", (usuario_id,))
            return conexao.execute("DELETE FROM fatos WHERE usuario_id = ?", (usuario_id,)).rowcount
