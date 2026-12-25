"""O YouTube com a conta do operador: credenciais OAuth, canal e envio (D-696).

As bibliotecas do Google (google-auth, google-auth-oauthlib e googleapiclient)
eram importadas pelos services. Aqui ficam as operações que eles pedem — ler e
renovar o token, autorizar no navegador, ler o título do canal, enviar o vídeo
em partes e colar a capa —, e a regra de cada caso de uso fica no service.

O `build` e as classes de mídia são lidos do módulo do googleapiclient na hora
da chamada, e não importados por nome: é por ali que os testes trocam o Google.
"""

from __future__ import annotations

from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path

from app.domain.publicacao.envio import EnvioIncerto
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow, WSGITimeoutError
from googleapiclient import discovery
from googleapiclient import http as google_http
from googleapiclient.errors import HttpError
from oauthlib.oauth2 import AccessDeniedError

Credenciais = Credentials

ANALYTICS_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"

# O que o login pede: envio, playlists e leitura das estatísticas (D-305). É a
# lista única; quem lê ou renova o token herda os escopos gravados nele.
ESCOPOS = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.upload",
    ANALYTICS_SCOPE,
]

# O que cada escopo libera, nas palavras da tela.
_O_QUE_LIBERA = {
    "https://www.googleapis.com/auth/youtube": "gerenciar o canal",
    "https://www.googleapis.com/auth/youtube.upload": "enviar vídeos",
    ANALYTICS_SCOPE: "ver as estatísticas",
}

# Tempo para escolher a conta, digitar a senha e consentir. Sem prazo, fechar a
# janela do Google deixava o login "em andamento" até o app reiniciar.
ESPERA_PELO_LOGIN_SEG = 300

_PARTE_DO_UPLOAD = 8 * 1024 * 1024


class LoginNaoConcluido(RuntimeError):
    """O login acabou sem uma credencial que sirva; a mensagem é para o operador."""


class _LoginComPrazo(InstalledAppFlow):
    def run_local_server(self, **opcoes):
        return super().run_local_server(timeout_seconds=ESPERA_PELO_LOGIN_SEG, **opcoes)


def permite_estatisticas(creds) -> bool:
    """O operador concedeu a leitura das estatísticas a esta credencial? (RN-57)"""
    return ANALYTICS_SCOPE in (getattr(creds, "scopes", None) or [])


def credenciais_do_arquivo(caminho: Path) -> Credentials:
    """Lê o token com os escopos gravados nele, os que o operador concedeu.

    Impor uma lista aqui estraga a renovação: com escopo a menos, o arquivo é
    regravado sem ele; com escopo a mais, o Google recusa (`invalid_scope`).
    """
    return Credentials.from_authorized_user_file(str(caminho), None)


def renovar(creds: Credentials) -> None:
    creds.refresh(Request())


def autorizar_no_navegador(client_secrets_path: str, scopes: list[str], porta: int) -> Credentials:
    """Abre o login do Google no navegador e espera a volta na porta local.

    Só devolve credencial com TODOS os `scopes`. A tela do Google deixa desmarcar
    permissão; nesse caso o oauthlib levanta um `Warning` com o que foi concedido
    (`new_scope`), aqui traduzido para o que faltou marcar.
    """
    flow = _LoginComPrazo.from_client_secrets_file(client_secrets_path, scopes)
    try:
        return flow.run_local_server(port=porta)
    except WSGITimeoutError as exc:
        raise LoginNaoConcluido("O login no Google não foi concluído a tempo.") from exc
    except AccessDeniedError as exc:
        raise LoginNaoConcluido("O acesso não foi autorizado na tela do Google.") from exc
    except Warning as aviso:
        faltam = [e for e in scopes if e not in (getattr(aviso, "new_scope", None) or [])]
        if not faltam:
            raise
        permissoes = " e ".join(_O_QUE_LIBERA.get(escopo, escopo) for escopo in faltam)
        raise LoginNaoConcluido(
            f"Na tela do Google, ficou sem marcar a permissão de {permissoes}. "
            "Conecte de novo e deixe todas marcadas."
        ) from aviso


def titulo_do_canal(creds) -> str:
    """Título do canal da conta; vazio se ela não tiver canal. Falha de rede sobe."""
    return canal_da_conta(creds)[1]


def canal_da_conta(creds) -> tuple[str, str]:
    """`(id, título)` do canal da conta; vazios se ela não tiver canal. Falha de rede sobe."""
    resp = _cliente(creds).channels().list(part="snippet", mine=True, maxResults=1).execute()
    items = resp.get("items", [])
    if not items:
        return "", ""
    return str(items[0].get("id") or ""), str(items[0].get("snippet", {}).get("title") or "")


# O servidor desistiu no meio, sem dizer o que fez com o vídeo.
_SEM_RESPOSTA = HTTPStatus.REQUEST_TIMEOUT


def proxima_parte(requisicao):
    """A próxima parte do vídeo. A queda no meio dele é dúvida, e não recusa (RN-67).

    Antes de a sessão de envio abrir (`resumable_uri`), nada do vídeo saiu daqui: a falha é
    comum, e dá para repetir.
    """
    try:
        return requisicao.next_chunk()
    except HttpError as exc:
        status = exc.resp.status
        sem_resposta = status >= HTTPStatus.INTERNAL_SERVER_ERROR or status == _SEM_RESPOSTA
        if sem_resposta and _comecou(requisicao):
            raise EnvioIncerto("YouTube", exc.reason or exc) from exc
        raise
    except Exception as exc:
        if _comecou(requisicao):
            raise EnvioIncerto("YouTube", exc) from exc
        raise


def _comecou(requisicao) -> bool:
    return getattr(requisicao, "resumable_uri", None) is not None


def enviar_video(creds, arquivo: Path, corpo: dict, ao_progredir: Callable[[int], None]) -> str:
    """Envia o vídeo em partes de 8 MB e devolve o id; `ao_progredir` recebe o %."""
    media = google_http.MediaFileUpload(
        str(arquivo), chunksize=_PARTE_DO_UPLOAD, resumable=True, mimetype="video/mp4"
    )
    requisicao = (
        _cliente(creds).videos().insert(part="snippet,status", body=corpo, media_body=media)
    )
    resposta = None
    while resposta is None:
        progresso, resposta = proxima_parte(requisicao)
        if progresso:
            ao_progredir(int(progresso.progress() * 100))
    return resposta["id"]


def definir_capa(creds, video_id: str, dados: bytes, mimetype: str) -> None:
    _cliente(creds).thumbnails().set(
        videoId=video_id, media_body=google_http.MediaInMemoryUpload(dados, mimetype=mimetype)
    ).execute()


def _cliente(creds):
    return discovery.build("youtube", "v3", credentials=creds)
