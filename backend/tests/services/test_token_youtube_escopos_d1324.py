"""Renovar o token do YouTube não pode apagar o escopo de estatísticas (D-1324).

O upload (`services/youtube.py`) e o login do app (`services/youtube_auth.py`)
liam o token passando a própria lista de escopos, sem `yt-analytics.readonly`.
A `google-auth` renova com a lista que recebeu e grava essa lista no arquivo: a
cada renovação o escopo de estatísticas sumia do `token.json`, e a sync das
métricas (`infrastructure/youtube_analytics.py`, que herda os escopos do arquivo)
passava a recusar. A leitura agora herda os escopos gravados, e os dois fluxos de
login pedem a mesma lista, com o escopo de estatísticas.
"""

from __future__ import annotations

import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from app.infrastructure import youtube_api
from app.infrastructure.youtube_analytics import ANALYTICS_SCOPE
from app.services import conta_do_destino, youtube, youtube_auth
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

_YOUTUBE = "https://www.googleapis.com/auth/youtube"
_UPLOAD = "https://www.googleapis.com/auth/youtube.upload"
_TRES = [_YOUTUBE, _UPLOAD, ANALYTICS_SCOPE]


def _token_vencido(caminho: Path, escopos: list[str]) -> None:
    caminho.write_text(
        json.dumps(
            {
                "token": "velho",
                "refresh_token": "r",
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": "c",
                "client_secret": "s",
                "scopes": escopos,
                "expiry": "2020-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )


@pytest.fixture
def pedidos_de_renovacao(monkeypatch):
    """Troca a ida ao Google: guarda os escopos que a renovação pediria."""
    pedidos: list[list[str] | None] = []

    def renovar(self, _request):
        pedidos.append(list(self._scopes) if self._scopes is not None else None)
        self.token = "novo"
        self.expiry = datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=1)

    monkeypatch.setattr(Credentials, "refresh", renovar)
    return pedidos


def _escopos_gravados(caminho: Path) -> list[str]:
    return json.loads(caminho.read_text(encoding="utf-8"))["scopes"]


def test_login_do_app_renova_sem_perder_o_escopo_de_estatisticas(
    tmp_path, monkeypatch, pedidos_de_renovacao
):
    token = tmp_path / "token.json"
    _token_vencido(token, _TRES)
    monkeypatch.setattr(youtube_auth, "youtube_token_path", lambda: token)

    creds = youtube_auth._carregar_credenciais_validas()

    assert creds is not None and creds.token == "novo"
    assert _escopos_gravados(token) == _TRES


def test_upload_renova_sem_perder_o_escopo_de_estatisticas(
    tmp_path, monkeypatch, pedidos_de_renovacao
):
    token = tmp_path / "token.json"
    _token_vencido(token, _TRES)
    segredos = tmp_path / "client_secrets.json"
    segredos.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(youtube, "youtube_token_path", lambda: token)
    monkeypatch.setattr(youtube, "youtube_client_secrets_path", lambda: segredos)
    monkeypatch.setattr(conta_do_destino, "credenciais_conferidas", lambda c: (c, None))

    creds, erro = youtube.YouTubeService._get_credentials()

    assert erro is None and creds.token == "novo"
    assert _escopos_gravados(token) == _TRES


def test_renovacao_nunca_pede_mais_do_que_o_token_tem(tmp_path, monkeypatch, pedidos_de_renovacao):
    """Pedir um escopo que não foi concedido dá `invalid_scope` no Google, e o
    upload apagaria o token: a renovação pede só o que está no arquivo."""
    token = tmp_path / "token.json"
    _token_vencido(token, [_YOUTUBE, _UPLOAD])
    monkeypatch.setattr(youtube_auth, "youtube_token_path", lambda: token)

    youtube_auth._carregar_credenciais_validas()

    assert pedidos_de_renovacao == [[_YOUTUBE, _UPLOAD]]


def test_login_pelo_app_pede_o_escopo_de_estatisticas(tmp_path, monkeypatch):
    pedidos = {}

    class _Fluxo:
        def run_local_server(self, port):
            return Credentials(token="t", refresh_token="r", client_id="c", client_secret="s")

    def de_arquivo(_caminho, scopes):
        pedidos["escopos"] = list(scopes)
        return _Fluxo()

    monkeypatch.setattr(InstalledAppFlow, "from_client_secrets_file", staticmethod(de_arquivo))

    youtube_auth._executar_fluxo("segredos.json", str(tmp_path / "token.json"))

    assert pedidos["escopos"] == _TRES


def test_script_de_terminal_usa_a_mesma_lista():
    script = Path(__file__).resolve().parents[2] / "dev-utils" / "auth_youtube.py"
    spec = importlib.util.spec_from_file_location("auth_youtube_d1324", script)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)

    assert modulo.SCOPES == youtube_api.ESCOPOS_DO_YOUTUBE == _TRES
