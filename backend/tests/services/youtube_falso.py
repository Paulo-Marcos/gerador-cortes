"""Google falso e canais de mentira para os testes do login do YouTube (RN-57).

O google-auth, o google-auth-oauthlib e o oauthlib são os de verdade; só saem de
cena o navegador e a rede. Nenhum token, segredo ou conta aqui existe.
"""

from __future__ import annotations

import json
import threading
import types
import urllib.request
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests
from app.core import channel_paths
from app.infrastructure import youtube_api
from google.auth.transport.requests import Request

YOUTUBE = "https://www.googleapis.com/auth/youtube"
UPLOAD = "https://www.googleapis.com/auth/youtube.upload"
ANALYTICS = "https://www.googleapis.com/auth/yt-analytics.readonly"
TRES_ESCOPOS = [YOUTUBE, UPLOAD, ANALYTICS]
SEM_ESTATISTICAS = [YOUTUBE, UPLOAD]


def montar_canais(monkeypatch, tmp_path: Path) -> Path:
    """Instância com os canais `alfa` (ativo) e `beta`, e o client_secrets de cada um."""
    raiz = tmp_path / "instance"
    segredos = tmp_path / "client_secrets.json"
    segredos.write_text(
        json.dumps(
            {
                "installed": {
                    "client_id": "cliente",
                    "client_secret": "segredo-falso",
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": ["http://localhost"],
                }
            }
        ),
        encoding="utf-8",
    )
    for canal in ("alfa", "beta"):
        (raiz / "channels" / canal / "youtube").mkdir(parents=True)
    monkeypatch.setattr(channel_paths, "_instance_root", lambda: raiz)
    ativar(raiz, "alfa")
    return raiz


def ativar(raiz: Path, canal: str) -> None:
    (raiz / "active-channel").write_text(canal, encoding="utf-8")


def token_de(raiz: Path, canal: str) -> Path:
    return raiz / "channels" / canal / "youtube" / "token.json"


def gravar_token(
    caminho: Path, escopos: list[str], *, acesso: str = "antigo", vencido: bool = False
) -> str:
    texto = json.dumps(
        {
            "token": acesso,
            "refresh_token": "renovacao",
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": "cliente",
            "client_secret": "segredo-falso",
            "scopes": escopos,
            "expiry": "2020-01-01T00:00:00Z" if vencido else "2099-01-01T00:00:00Z",
        }
    )
    caminho.write_text(texto, encoding="utf-8")
    return texto


def lido(caminho: Path) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8"))


def renovacao_responde(monkeypatch, *, status: int = 200, corpo: dict | None = None, erro=None):
    """O endpoint de renovação do Google: resposta, recusa ou queda de rede."""

    def responder(_self, url, method="GET", body=None, **_kwargs):
        if erro:
            raise erro
        dados = corpo or {"access_token": "renovado", "expires_in": 3600}
        return types.SimpleNamespace(status=status, headers={}, data=json.dumps(dados).encode())

    monkeypatch.setattr(Request, "__call__", responder)


class Navegador:
    """O navegador do operador: abre a tela do Google e volta com a resposta dele."""

    def __init__(self, volta: dict | None, antes_de_voltar=None):
        self.volta = volta
        self.antes_de_voltar = antes_de_voltar

    def open(self, url, **_kwargs):
        pedido = {chave: valor[0] for chave, valor in parse_qs(urlparse(url).query).items()}
        if self.antes_de_voltar:
            self.antes_de_voltar()
        if self.volta is not None:
            volta = "&".join(f"{k}={v}" for k, v in self.volta.items())
            endereco = f"{pedido['redirect_uri']}?state={pedido['state']}&{volta}"
            threading.Thread(target=_visitar, args=(endereco,), daemon=True).start()
        return True


def _visitar(endereco: str) -> None:
    abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    abridor.open(endereco, timeout=10).read()


def google_do_login(
    monkeypatch,
    *,
    concedidos: list[str] | None = None,
    volta: dict | None = None,
    conta=("UCalfa", "Canal Alfa"),
    com_renovacao: bool = True,
    antes_de_voltar=None,
) -> None:
    """O login inteiro: consentimento no navegador, troca do código e a conta escolhida.

    `conta` pode ser uma exceção: a API do YouTube que não respondeu.
    """
    navegador = Navegador(volta or {"code": "codigo"}, antes_de_voltar)
    monkeypatch.setattr(webbrowser, "get", lambda _nome=None: navegador)

    def trocar_o_codigo(_self, _metodo, _url, **_kwargs):
        corpo = {
            "access_token": "novo",
            "expires_in": 3600,
            "token_type": "Bearer",
            "scope": " ".join(concedidos or TRES_ESCOPOS),
        }
        if com_renovacao:
            corpo["refresh_token"] = "renovacao-nova"
        resposta = requests.Response()
        resposta.status_code = 200
        resposta._content = json.dumps(corpo).encode()
        resposta.request = requests.Request("POST", "https://oauth2.googleapis.com").prepare()
        return resposta

    monkeypatch.setattr(requests.Session, "request", trocar_o_codigo)

    def canal_da_conta(_creds):
        if isinstance(conta, Exception):
            raise conta
        return conta

    monkeypatch.setattr(youtube_api, "canal_da_conta", canal_da_conta)
