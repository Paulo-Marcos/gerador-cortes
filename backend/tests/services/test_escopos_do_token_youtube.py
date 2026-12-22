"""Issue #576: renovar o token do YouTube não pode mudar os escopos dele.

Três portas leem e regravam o mesmo `token.json`: o envio de vídeo, o selo de
conexão da tela de Canais e a sincronização das estatísticas. Aqui o google-auth
é o de verdade; só a rede é trocada, por um Google falso que segue a RFC 6749
§6: pedir na renovação um escopo que o operador não concedeu dá `invalid_scope`.
"""

from __future__ import annotations

import importlib.util
import json
import types
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from app.infrastructure import youtube_analytics, youtube_api
from app.services import conta_do_destino, youtube, youtube_auth
from google.auth.transport.requests import Request

YOUTUBE = "https://www.googleapis.com/auth/youtube"
UPLOAD = "https://www.googleapis.com/auth/youtube.upload"
ANALYTICS = "https://www.googleapis.com/auth/yt-analytics.readonly"
TRES_ESCOPOS = [YOUTUBE, UPLOAD, ANALYTICS]
SEM_ESTATISTICAS = [YOUTUBE, UPLOAD]


def _renovar_pelo_envio():
    creds, erro = youtube.YouTubeService._get_credentials()
    assert erro is None
    return creds


PORTAS = {
    "envio": _renovar_pelo_envio,
    "selo_da_tela": youtube_auth._carregar_credenciais_validas,
    "estatisticas": youtube_analytics.carregar_credenciais,
}


@pytest.fixture
def token(tmp_path, monkeypatch):
    caminho = tmp_path / "token.json"
    segredos = tmp_path / "client_secrets.json"
    segredos.write_text("{}", encoding="utf-8")
    for modulo in (youtube, youtube_auth, youtube_analytics):
        monkeypatch.setattr(modulo, "youtube_token_path", lambda: caminho)
        monkeypatch.setattr(modulo, "youtube_client_secrets_path", lambda: segredos)
    monkeypatch.setattr(conta_do_destino, "credenciais_conferidas", lambda creds: (creds, None))
    return caminho


def _gravar_vencido(caminho: Path, escopos: list[str]) -> None:
    caminho.write_text(
        json.dumps(
            {
                "token": "vencido",
                "refresh_token": "renovacao",
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": "cliente",
                "client_secret": "segredo",
                "scopes": escopos,
                "expiry": "2020-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )


def _google_que_concedeu(monkeypatch, concedidos: list[str]) -> None:
    def responder(_self, url, method="GET", body=None, **_kwargs):
        pedidos = parse_qs((body or b"").decode()).get("scope", [" ".join(concedidos)])[0].split()
        if set(pedidos) - set(concedidos):
            return types.SimpleNamespace(status=400, headers={}, data=b'{"error": "invalid_scope"}')
        corpo = {"access_token": "novo", "expires_in": 3600, "scope": " ".join(pedidos)}
        return types.SimpleNamespace(status=200, headers={}, data=json.dumps(corpo).encode())

    monkeypatch.setattr(Request, "__call__", responder)


def _gravado(caminho: Path) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8"))


@pytest.mark.parametrize("porta", PORTAS)
def test_renovar_mantem_os_tres_escopos_no_arquivo(token, monkeypatch, porta):
    _gravar_vencido(token, TRES_ESCOPOS)
    _google_que_concedeu(monkeypatch, TRES_ESCOPOS)

    assert PORTAS[porta]() is not None

    assert _gravado(token)["token"] == "novo"
    assert _gravado(token)["scopes"] == TRES_ESCOPOS


def test_estatisticas_seguem_valendo_depois_que_o_envio_renova(token, monkeypatch):
    """O defeito como o operador o via: o envio renovava, a sync do dia caía."""
    _gravar_vencido(token, TRES_ESCOPOS)
    _google_que_concedeu(monkeypatch, TRES_ESCOPOS)

    _renovar_pelo_envio()

    assert ANALYTICS in youtube_analytics.carregar_credenciais().scopes


@pytest.mark.parametrize("porta", ["envio", "selo_da_tela"])
def test_token_antigo_sem_estatisticas_continua_enviando(token, monkeypatch, porta):
    """Pedir ao token antigo o escopo que ele não tem dá `invalid_scope`, e o
    envio apaga o token quando a renovação falha: o canal pararia de publicar."""
    _gravar_vencido(token, SEM_ESTATISTICAS)
    _google_que_concedeu(monkeypatch, SEM_ESTATISTICAS)

    assert PORTAS[porta]() is not None

    assert _gravado(token)["token"] == "novo"
    # O arquivo não promete o que a conta não concedeu: a sync ainda sabe pedir.
    assert _gravado(token)["scopes"] == SEM_ESTATISTICAS


def test_token_antigo_sem_estatisticas_pede_reautorizacao_na_sync(token, monkeypatch):
    _gravar_vencido(token, SEM_ESTATISTICAS)
    _google_que_concedeu(monkeypatch, SEM_ESTATISTICAS)

    with pytest.raises(youtube_analytics.YoutubeAnalyticsError) as falha:
        youtube_analytics.carregar_credenciais()

    assert falha.value.precisa_reautorizar is True
    assert token.exists()


def test_login_pela_tela_pede_os_tres_escopos(tmp_path, monkeypatch):
    pedidos = []

    def autorizar(_segredos, escopos, _porta):
        pedidos.extend(escopos)
        return types.SimpleNamespace(to_json=lambda: "{}")

    monkeypatch.setattr(youtube_api, "autorizar_no_navegador", autorizar)

    youtube_auth._executar_fluxo("segredos.json", str(tmp_path / "token.json"))

    assert pedidos == TRES_ESCOPOS


def test_o_script_de_login_usa_a_mesma_lista():
    script = Path(__file__).resolve().parents[2] / "dev-utils" / "auth_youtube.py"
    spec = importlib.util.spec_from_file_location("auth_youtube_576", script)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)

    assert modulo.SCOPES is youtube_api.ESCOPOS
