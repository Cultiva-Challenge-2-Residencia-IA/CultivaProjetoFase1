"""Download restrito aos domínios confiáveis do corpus (issue #106).

Toda URL, inclusive cada salto de um redirecionamento, é conferida contra
`corpus/fontes_confiaveis.yaml` antes da requisição. Os redirecionamentos não são seguidos pela
biblioteca: o coletor confere o destino e só então faz a próxima requisição.

Só a biblioteca padrão e o PyYAML, para rodar no ambiente do corpus (`corpus/.venv`) e no da aplicação.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import ssl
import time
from typing import Callable, Dict, List, Tuple
import urllib.error
import urllib.request
from urllib.parse import unquote, urljoin, urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[2]
LISTA_PADRAO = ROOT / "corpus/fontes_confiaveis.yaml"
# Nome genérico, sem e-mail nem dado de quem roda o coletor.
USER_AGENT = "CULTIVA-coletor/1 (projeto academico; corpus com curadoria)"
LIMITE_BYTES = 300 * 1024 * 1024
MAX_SALTOS = 5
TEMPO_LIMITE = 60.0
# O TEMPO_LIMITE vale para cada leitura do socket; um servidor que manda poucos bytes por vez
# prenderia a coleta até o limite de tamanho. O download inteiro tem este prazo.
TEMPO_TOTAL = 600.0
BLOCO = 1024 * 1024
REDIRECIONAMENTOS = {301, 302, 303, 307, 308}
BOM = b"\xef\xbb\xbf"


class DominioNaoPermitido(ValueError):
    """URL fora da lista de domínios confiáveis (ou fora de HTTPS)."""


class ColetaFalhou(RuntimeError):
    """O servidor não entregou o documento esperado."""


@dataclass(frozen=True)
class Dominio:
    host: str
    instituicao: str
    subdominios: bool = False
    caminhos: Tuple[str, ...] = ()

    def aceita(self, host: str, caminho: str) -> bool:
        if not (host == self.host or (self.subdominios and host.endswith("." + self.host))):
            return False
        return not self.caminhos or any(caminho.startswith(prefixo) for prefixo in self.caminhos)


@dataclass(frozen=True)
class ListaDeDominios:
    dominios: Tuple[Dominio, ...]
    version: int
    sha256: str
    caminho: str

    @classmethod
    def carregar(cls, caminho: Path = LISTA_PADRAO) -> "ListaDeDominios":
        bruto = Path(caminho).read_bytes()
        dados = yaml.safe_load(bruto)
        dominios = []
        for item in dados["dominios"]:
            host = str(item["host"]).strip().lower()
            caminhos = tuple(item.get("caminhos") or ())
            if not host or "/" in host or any(not c.startswith("/") for c in caminhos):
                raise ValueError(f"Entrada inválida na lista de domínios: {item!r}")
            dominios.append(Dominio(host, item["instituicao"], bool(item.get("subdominios", False)), caminhos))
        try:
            relativo = str(Path(caminho).resolve().relative_to(ROOT))
        except ValueError:
            relativo = str(caminho)
        return cls(tuple(dominios), int(dados["version"]), hashlib.sha256(bruto).hexdigest(), relativo)

    def regra(self, url: str) -> Dominio:
        """Regra que aceita a URL; levanta DominioNaoPermitido se nenhuma aceitar."""
        partes = urlsplit(url)
        if partes.scheme != "https":
            raise DominioNaoPermitido(f"Só HTTPS é aceito: {url}")
        if partes.username or partes.password:
            raise DominioNaoPermitido(f"URL com usuário ou senha: {url}")
        try:
            porta = partes.port
        except ValueError as erro:
            raise DominioNaoPermitido(f"Porta inválida: {url}") from erro
        if porta not in (None, 443):
            raise DominioNaoPermitido(f"Só a porta padrão do HTTPS é aceita: {url}")
        host = (partes.hostname or "").rstrip(".").lower()
        caminho = partes.path or "/"
        # "/saude/../educacao" passaria no prefixo e seria normalizado pelo servidor.
        # A barra invertida também vale: alguns servidores a normalizam para "/" ("..%5c").
        if ".." in unquote(caminho).replace("\\", "/").split("/"):
            raise DominioNaoPermitido(f"Caminho com '..': {url}")
        for dominio in self.dominios:
            if dominio.aceita(host, caminho):
                return dominio
        raise DominioNaoPermitido(f"Domínio fora da lista de fontes confiáveis ({self.caminho}): {host}{caminho}")

    def permitido(self, url: str) -> bool:
        try:
            self.regra(url)
        except DominioNaoPermitido:
            return False
        return True


@dataclass
class Resposta:
    status: int
    headers: Dict[str, str]
    corpo: bytes


# Uma requisição GET, sem seguir redirecionamentos: (url, tempo limite, limite de bytes) -> Resposta.
Transporte = Callable[[str, float, int], Resposta]


class _SemRedirecionamento(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None  # o 3xx volta como HTTPError, e o coletor confere o destino


def contexto_tls() -> ssl.SSLContext:
    """Contexto TLS com verificação sempre ligada.

    O Python do python.org no macOS vem sem certificados raiz (0 CAs) até rodar o "Install
    Certificates.command"; nesse caso, usa o pacote certifi. `SSL_CERT_FILE` continua valendo.
    """
    contexto = ssl.create_default_context()
    if contexto.cert_store_stats()["x509_ca"] == 0 and not os.environ.get("SSL_CERT_FILE"):
        try:
            import certifi
        except ImportError as erro:
            raise ColetaFalhou("Sem certificados raiz para conferir o HTTPS: instale o certifi "
                               "(corpus/scripts/requirements.txt) ou defina SSL_CERT_FILE.") from erro
        contexto.load_verify_locations(certifi.where())
    return contexto


def ler_com_prazo(resposta, limite: int, prazo: float, relogio: Callable[[], float] = time.monotonic) -> bytes:
    """Lê em blocos até `limite + 1` bytes (para detectar o excesso), dentro do prazo total."""
    inicio = relogio()
    partes: List[bytes] = []
    lidos = 0
    while lidos <= limite:
        bloco = resposta.read(min(BLOCO, limite + 1 - lidos))
        if not bloco:
            break
        partes.append(bloco)
        lidos += len(bloco)
        if relogio() - inicio > prazo:
            raise ColetaFalhou(f"Download passou do tempo total de {prazo:.0f} s.")
    return b"".join(partes)


def transporte_urllib(url: str, tempo_limite: float, limite: int) -> Resposta:
    opener = urllib.request.build_opener(_SemRedirecionamento, urllib.request.HTTPSHandler(context=contexto_tls()))
    requisicao = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        with opener.open(requisicao, timeout=tempo_limite) as resposta:
            status, headers = resposta.status, resposta.headers
            corpo = ler_com_prazo(resposta, limite, TEMPO_TOTAL)
    except urllib.error.HTTPError as erro:
        status, headers, corpo = erro.code, erro.headers, b""
    except urllib.error.URLError as erro:
        raise ColetaFalhou(f"Falha de conexão em {url}: {erro.reason}") from erro
    if len(corpo) > limite:
        raise ColetaFalhou(f"Documento maior que o limite de {limite} bytes: {url}")
    return Resposta(status, {k.lower(): v for k, v in headers.items()}, corpo)


@dataclass
class Download:
    url_solicitada: str
    url_final: str
    saltos: List[Dict[str, object]]
    content_type: str
    corpo: bytes
    obtido_em: str
    regra: Dominio
    cabecalhos: Dict[str, str] = field(default_factory=dict)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.corpo).hexdigest()


def baixar(url: str, lista: ListaDeDominios, transporte: Transporte = transporte_urllib,
           tempo_limite: float = TEMPO_LIMITE, limite: int = LIMITE_BYTES, max_saltos: int = MAX_SALTOS) -> Download:
    """Baixa a URL conferindo cada salto contra a lista; nada é gravado em disco aqui."""
    saltos: List[Dict[str, object]] = []
    atual = url
    for _ in range(max_saltos + 1):
        regra = lista.regra(atual)
        resposta = transporte(atual, tempo_limite, limite)
        saltos.append({"url": atual, "status": resposta.status})
        if resposta.status in REDIRECIONAMENTOS:
            destino = resposta.headers.get("location")
            if not destino:
                raise ColetaFalhou(f"Redirecionamento sem destino em {atual}")
            atual = urljoin(atual, destino)
            continue
        if resposta.status != 200:
            raise ColetaFalhou(f"HTTP {resposta.status} em {atual}")
        guardados = {k: v for k, v in resposta.headers.items()
                     if k in {"content-type", "content-length", "last-modified", "etag"}}
        return Download(url, atual, saltos, resposta.headers.get("content-type", ""), resposta.corpo,
                        datetime.now(timezone.utc).replace(microsecond=0).isoformat(), regra, guardados)
    raise ColetaFalhou(f"Mais de {max_saltos} redirecionamentos a partir de {url}")


def obter_json(url: str, lista: ListaDeDominios, transporte: Transporte = transporte_urllib) -> dict:
    download = baixar(url, lista, transporte, limite=20 * 1024 * 1024)
    try:
        return json.loads(download.corpo.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as erro:
        raise ColetaFalhou(f"Resposta não é JSON: {url}") from erro


def detectar_formato(corpo: bytes) -> str:
    """"pdf", "jats" ou "html", pelos mesmos critérios do verify_corpus.py; senão, ColetaFalhou.

    Evita gravar como original uma página de login, de erro ou de desafio no lugar do documento.
    """
    if corpo.startswith(b"%PDF-"):
        return "pdf"
    inicio = corpo.removeprefix(BOM).lstrip()[:2048].lower()
    if inicio.startswith(b"<!doctype html") or inicio.startswith(b"<html"):
        return "html"
    if (inicio.startswith(b"<?xml") or inicio.startswith(b"<!doctype article") or inicio.startswith(b"<article")) and b"<article" in inicio:
        return "jats"
    raise ColetaFalhou("Formato não reconhecido: o servidor não entregou PDF, HTML nem JATS XML.")


EXTENSOES = {"pdf": ".pdf", "html": ".html", "jats": ".xml"}
