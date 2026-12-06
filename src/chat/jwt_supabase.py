"""Validação do JWT da sessão do Supabase Auth pelo JWKS do projeto (issue #167).

O app chama a API direto com `Authorization: Bearer <jwt da sessão>`. O Supabase assina o JWT com
chave assimétrica (ES256) e publica a chave pública em `<CULTIVA_SUPABASE_URL>/auth/v1/.well-known/jwks.json`.
Nenhum segredo é compartilhado com o app.

Conferido em cada token: assinatura (só algoritmos assimétricos; `HS256` e `none` são recusados),
`exp`, `aud = authenticated` e `iss = <CULTIVA_SUPABASE_URL>/auth/v1`. O id do Usuário é o `sub`.
O JWKS fica em cache e é buscado de novo quando aparece um `kid` desconhecido. Falha ao buscar o
JWKS levanta `JwksIndisponivel` (a API responde 503, não 401). O token nunca vai para log nem para
mensagem de erro.
"""

import threading
import time
from typing import Callable, Dict, Optional

import httpx
import jwt
from jwt import PyJWK

from src.chat.autenticacao import TAMANHO_MAXIMO_DO_TOKEN, TAMANHO_MAXIMO_DO_USUARIO, TokenInvalido

ALGORITMOS = ("ES256", "RS256", "EdDSA")
AUDIENCIA = "authenticated"
VALIDADE_DO_CACHE_S = 600
TEMPO_MINIMO_ENTRE_BUSCAS_S = 30
TIMEOUT_DA_BUSCA_S = 5.0


class JwksIndisponivel(Exception):
    """Não foi possível obter o JWKS do projeto (a API responde 503)."""


def _buscar_jwks(url: str) -> dict:
    try:
        resposta = httpx.get(url, timeout=TIMEOUT_DA_BUSCA_S)
        resposta.raise_for_status()
        dados = resposta.json()
    except (httpx.HTTPError, ValueError):
        raise JwksIndisponivel("JWKS indisponível.") from None
    if not isinstance(dados, dict) or not isinstance(dados.get("keys"), list):
        raise JwksIndisponivel("JWKS indisponível.")
    return dados


class VerificadorSupabase:
    def __init__(self, url_do_projeto: str, buscar: Callable[[str], dict] = _buscar_jwks,
                 relogio: Callable[[], float] = time.time):
        base = url_do_projeto.strip().rstrip("/")
        self.emissor = f"{base}/auth/v1"
        self.url_jwks = f"{self.emissor}/.well-known/jwks.json"
        self._buscar = buscar
        self._relogio = relogio
        self._chaves: Dict[str, PyJWK] = {}
        self._buscado_em: Optional[float] = None
        self._trava = threading.Lock()

    def _atualizar(self) -> None:
        dados = self._buscar(self.url_jwks)
        chaves: Dict[str, PyJWK] = {}
        for item in dados["keys"]:
            try:
                chave = PyJWK(item)
            except Exception:  # chave de tipo não suportado: ignora, as demais valem
                continue
            if chave.key_id:
                chaves[chave.key_id] = chave
        self._chaves = chaves
        self._buscado_em = self._relogio()

    def _chave(self, kid: str) -> PyJWK:
        with self._trava:
            agora = self._relogio()
            vencido = self._buscado_em is None or agora - self._buscado_em > VALIDADE_DO_CACHE_S
            if vencido:
                self._atualizar()
            elif kid not in self._chaves and agora - self._buscado_em >= TEMPO_MINIMO_ENTRE_BUSCAS_S:
                self._atualizar()  # kid novo (rotação de chave): busca de novo, com intervalo mínimo
            chave = self._chaves.get(kid)
        if chave is None:
            raise TokenInvalido("Token inválido.")
        return chave

    def verificar(self, token: str) -> str:
        """Devolve o `sub` de um JWT válido; senão, `TokenInvalido` sem detalhar o motivo."""
        if not token or len(token) > TAMANHO_MAXIMO_DO_TOKEN:
            raise TokenInvalido("Token inválido.")
        try:
            cabecalho = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            raise TokenInvalido("Token inválido.") from None
        algoritmo, kid = cabecalho.get("alg"), cabecalho.get("kid")
        if algoritmo not in ALGORITMOS or not isinstance(kid, str) or not kid:
            raise TokenInvalido("Token inválido.")
        chave = self._chave(kid)
        try:
            dados = jwt.decode(token, chave.key, algorithms=[algoritmo], audience=AUDIENCIA,
                               issuer=self.emissor, options={"require": ["exp", "sub", "aud", "iss"]})
        except jwt.PyJWTError:
            raise TokenInvalido("Token inválido.") from None
        usuario = dados.get("sub")
        if not isinstance(usuario, str) or not usuario or len(usuario) > TAMANHO_MAXIMO_DO_USUARIO:
            raise TokenInvalido("Token inválido.")
        return usuario


_verificadores: Dict[str, VerificadorSupabase] = {}
_trava_global = threading.Lock()


def verificador_do_ambiente(url_do_projeto: str) -> VerificadorSupabase:
    """Um verificador por URL, para o cache do JWKS valer entre pedidos."""
    with _trava_global:
        if url_do_projeto not in _verificadores:
            _verificadores[url_do_projeto] = VerificadorSupabase(url_do_projeto)
        return _verificadores[url_do_projeto]
