"""JWT do Supabase Auth pelo JWKS (issue #167): par de chaves ES256 gerado aqui e JWKS falso, sem rede."""

import json
import time

from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
import jwt
import pytest

import src.api as api
from src.chat.autenticacao import TokenInvalido
from src.chat.jwt_supabase import JwksIndisponivel, VerificadorSupabase

URL = "https://projeto.supabase.co"
EMISSOR = f"{URL}/auth/v1"


def _par(kid: str):
    privada = ec.generate_private_key(ec.SECP256R1())
    jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(privada.public_key()))
    jwk.update({"kid": kid, "alg": "ES256", "use": "sig"})
    return privada, jwk


def _token(privada, kid="k1", alg="ES256", **mudancas):
    agora = int(time.time())
    corpo = {"sub": "user-1", "aud": "authenticated", "iss": EMISSOR, "iat": agora, "exp": agora + 600}
    corpo.update(mudancas)
    corpo = {k: v for k, v in corpo.items() if v is not None}
    return jwt.encode(corpo, privada, algorithm=alg, headers={"kid": kid})


@pytest.fixture
def chaves():
    privada, jwk = _par("k1")
    return privada, [jwk]


def _verificador(jwks, buscas=None, relogio=time.time):
    def buscar(_url):
        if buscas is not None:
            buscas.append(1)
        if isinstance(jwks, Exception):
            raise jwks
        return {"keys": list(jwks)}
    return VerificadorSupabase(URL, buscar=buscar, relogio=relogio)


def test_token_valido_devolve_o_sub(chaves):
    privada, jwks = chaves
    assert _verificador(jwks).verificar(_token(privada)) == "user-1"


@pytest.mark.parametrize("mudanca", [
    {"exp": int(time.time()) - 10},
    {"aud": "outro"},
    {"iss": "https://outro.supabase.co/auth/v1"},
    {"sub": None},
])
def test_token_com_declaracao_errada_e_recusado(chaves, mudanca):
    privada, jwks = chaves
    with pytest.raises(TokenInvalido):
        _verificador(jwks).verificar(_token(privada, **mudanca))


def test_assinatura_de_outra_chave_e_recusada(chaves):
    _, jwks = chaves
    outra, _ = _par("k1")
    with pytest.raises(TokenInvalido):
        _verificador(jwks).verificar(_token(outra))


def test_hs256_e_none_sao_recusados(chaves):
    _, jwks = chaves
    corpo = {"sub": "u", "aud": "authenticated", "iss": EMISSOR, "exp": int(time.time()) + 600}
    hs = jwt.encode(corpo, "x" * 40, algorithm="HS256", headers={"kid": "k1"})
    sem = jwt.encode(corpo, None, algorithm="none", headers={"kid": "k1"})
    for token in (hs, sem):
        with pytest.raises(TokenInvalido):
            _verificador(jwks).verificar(token)


def test_lixo_e_recusado(chaves):
    _, jwks = chaves
    for token in ("", "abc", "a.b.c", "x" * 5000):
        with pytest.raises(TokenInvalido):
            _verificador(jwks).verificar(token)


def test_kid_desconhecido_busca_de_novo_respeitando_o_intervalo(chaves):
    privada, jwks = chaves
    nova, jwk_novo = _par("k2")
    buscas, hora = [], [1000.0]
    conjunto = list(jwks)
    verificador = VerificadorSupabase(URL, buscar=lambda _u: (buscas.append(1), {"keys": list(conjunto)})[1],
                                      relogio=lambda: hora[0])
    assert verificador.verificar(_token(privada)) == "user-1"
    conjunto.append(jwk_novo)
    with pytest.raises(TokenInvalido):  # dentro do intervalo mínimo: não busca de novo
        verificador.verificar(_token(nova, kid="k2"))
    assert len(buscas) == 1
    hora[0] += 60
    assert verificador.verificar(_token(nova, kid="k2")) == "user-1"
    assert len(buscas) == 2


def test_falha_no_jwks_e_indisponivel_e_nao_recusa():
    privada, _ = _par("k1")
    with pytest.raises(JwksIndisponivel):
        _verificador(JwksIndisponivel("x")).verificar(_token(privada))


# --- pela API -------------------------------------------------------------------------------------

@pytest.fixture
def cliente(monkeypatch, chaves):
    privada, jwks = chaves
    monkeypatch.setenv("CULTIVA_SUPABASE_URL", URL)
    monkeypatch.delenv("CULTIVA_AUTH_SEGREDO", raising=False)
    monkeypatch.delenv("CULTIVA_AUTH_DESLIGADA", raising=False)
    verificador = _verificador(jwks)
    monkeypatch.setattr(api, "verificador_do_ambiente", lambda _url: verificador)
    api._janelas_de_uso.clear()
    return TestClient(api.app), privada


def test_multimodal_sem_token_da_401(cliente):
    http, _ = cliente
    for caminho in ("/multimodal/pdf/resumo", "/multimodal/imagem/rotulo", "/multimodal/imagem/documento/resumo"):
        assert http.post(caminho).status_code == 401


def test_multimodal_com_token_passa_da_autenticacao(cliente):
    http, privada = cliente
    r = http.post("/multimodal/pdf/resumo", headers={"Authorization": f"Bearer {_token(privada)}"})
    assert r.status_code == 422  # autenticado; falta o arquivo


def test_token_invalido_da_401_sem_detalhar(cliente):
    http, privada = cliente
    r = http.post("/multimodal/pdf/resumo", headers={"Authorization": f"Bearer {_token(privada, aud='x')}"})
    assert r.status_code == 401 and r.json()["detail"] == "Token inválido."


def test_jwks_fora_do_ar_da_503(monkeypatch, cliente):
    http, privada = cliente

    class Quebrado:
        def verificar(self, _t):
            raise JwksIndisponivel("x")
    monkeypatch.setattr(api, "verificador_do_ambiente", lambda _u: Quebrado())
    r = http.post("/multimodal/pdf/resumo", headers={"Authorization": f"Bearer {_token(privada)}"})
    assert r.status_code == 503


def test_limite_por_minuto_da_429(monkeypatch, cliente):
    http, privada = cliente
    monkeypatch.setattr(api, "LIMITE_POR_MINUTO", 2)
    cab = {"Authorization": f"Bearer {_token(privada)}"}
    codigos = [http.post("/multimodal/pdf/resumo", headers=cab).status_code for _ in range(3)]
    assert codigos == [422, 422, 429]
    outro = {"Authorization": f"Bearer {_token(privada, sub='user-2')}"}
    assert http.post("/multimodal/pdf/resumo", headers=outro).status_code == 422


def test_hmac_v1_continua_aceito_junto_do_supabase(monkeypatch, cliente):
    from src.chat.autenticacao import emitir_token
    http, _ = cliente
    segredo = "segredo-de-teste-com-pelo-menos-32-caracteres"
    monkeypatch.setenv("CULTIVA_AUTH_SEGREDO", segredo)
    token = emitir_token("user-9", segredo.encode())
    r = http.post("/multimodal/pdf/resumo", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 422
