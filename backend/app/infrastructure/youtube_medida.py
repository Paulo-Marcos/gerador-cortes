"""As consultas ao YouTube Analytics para a medida de 28 dias (RN-65) e a curva (RN-70).

Usa o login e a tradução de erros do `youtube_analytics`. Bloqueante: chame por
`asyncio.to_thread`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from http import HTTPStatus

from app.domain.publicacao.janela_da_medida import METRICA_COMPARAVEL, ConsultaDaMedida
from app.infrastructure.youtube_analytics import YoutubeAnalyticsError, _traduzir_http_error
from google.auth.exceptions import GoogleAuthError
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

_CONTAGENS = (METRICA_COMPARAVEL, "views", "likes", "comments")
_METRICAS = ",".join((*_CONTAGENS, "averageViewPercentage"))

_PONTO_DO_VIDEO = "elapsedVideoTimeRatio"
_PUBLICO_NO_PONTO = "audienceWatchRatio"

# O YouTube leva de 2 a 3 dias para fechar um dia; a folga cobre um atraso maior.
_DIAS_PROCURADOS = 14


class ConsultaRecusada(YoutubeAnalyticsError):
    """O YouTube não aceitou ESTA consulta (HTTP 400); a próxima pode passar."""


@dataclass(frozen=True)
class NumerosDoVideo:
    views: int
    views_comparaveis: int
    curtidas: int
    comentarios: int
    retencao_media_pct: float | None


class ClienteDaMedida:
    """O cliente do Analytics de uma rodada: montado uma vez, usado em todas as consultas."""

    def __init__(self, creds: Credentials):
        self._api = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)

    def ultimo_dia_completo(self, hoje: date) -> date | None:
        """O último dia que o YouTube já fechou para todas as métricas da medida."""
        linhas = self._consultar(
            inicio=hoje - timedelta(days=_DIAS_PROCURADOS), fim=hoje, dimensions="day"
        )
        return max((date.fromisoformat(linha["day"]) for linha in linhas), default=None)

    def numeros(self, consulta: ConsultaDaMedida) -> dict[str, NumerosDoVideo]:
        """Os números de cada vídeo na janela.

        O vídeo sem linha na resposta, ou com uma contagem vazia, não entra: vazio não é
        zero, e a falta de um não pode derrubar os outros.
        """
        linhas = self._consultar(
            inicio=consulta.inicio,
            fim=consulta.fim,
            dimensions="video",
            filters="video==" + ",".join(consulta.video_ids),
            maxResults=len(consulta.video_ids),
        )
        return {
            linha["video"]: NumerosDoVideo(
                views=int(linha["views"]),
                views_comparaveis=int(linha[METRICA_COMPARAVEL]),
                curtidas=int(linha["likes"]),
                comentarios=int(linha["comments"]),
                retencao_media_pct=linha["averageViewPercentage"],
            )
            for linha in linhas
            if all(linha[contagem] is not None for contagem in _CONTAGENS)
        }

    def curva(self, video_id: str, inicio: date, fim: date) -> tuple[float, ...]:
        """Quanto do público via cada 1% do vídeo, do começo ao fim. O YouTube responde um
        vídeo por consulta, e devolve vazio no que quase ninguém viu."""
        linhas = self._consultar(
            inicio=inicio,
            fim=fim,
            metrics=_PUBLICO_NO_PONTO,
            dimensions=_PONTO_DO_VIDEO,
            filters=f"video=={video_id}",
        )
        linhas.sort(key=lambda linha: linha[_PONTO_DO_VIDEO])
        return tuple(
            linha[_PUBLICO_NO_PONTO] for linha in linhas if linha[_PUBLICO_NO_PONTO] is not None
        )

    def _consultar(
        self, *, inicio: date, fim: date, metrics: str = _METRICAS, **parametros
    ) -> list[dict]:
        pedido = self._api.reports().query(
            ids="channel==MINE",
            startDate=inicio.isoformat(),
            endDate=fim.isoformat(),
            metrics=metrics,
            **parametros,
        )
        try:
            resposta = pedido.execute()
        except HttpError as exc:
            erro = _traduzir_http_error(exc, contexto="medir os 28 dias dos vídeos")
            if exc.resp.status == HTTPStatus.BAD_REQUEST:
                raise ConsultaRecusada(str(erro)) from exc
            raise erro from exc
        except (OSError, GoogleAuthError) as exc:
            raise YoutubeAnalyticsError(f"O YouTube não respondeu à medida: {exc}") from exc
        nomes = [coluna["name"] for coluna in resposta.get("columnHeaders") or []]
        return [dict(zip(nomes, linha, strict=True)) for linha in resposta.get("rows") or []]
