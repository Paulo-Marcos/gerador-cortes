"""O que ainda se faz com um vídeo que já está no canal (RN-51).

O YouTube não desfaz um envio. Daqui em diante, nenhuma falha pode virar erro: o item com
erro seria repetido, e o vídeo sairia em dobro. O que não deu certo vira aviso, com o que o
operador faz para completar.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.core.logging import operational_error
from app.database import AsyncSessionLocal
from app.models import Corte
from app.services.media_retention import MediaRetentionService


@dataclass(frozen=True)
class Passo:
    falta: str
    saida: str


CAPA = Passo("a capa não entrou", "Troque no YouTube Studio.")
PLAYLIST = Passo("não entrou na playlist da live", "Adicione pelo YouTube Studio.")
MARCADOR = Passo("o arquivo com o número do corte não foi criado", "O vídeo não depende dele.")
LIMPEZA = Passo("a limpeza dos arquivos dele falhou", "Eles ficam no disco até a limpeza da live.")

# O item já está certo na tela, e o link já foi gravado ou avisado: só vai para o log.
DESFECHO = Passo("o recado do lote não foi gravado", "O link foi tratado antes.")


def registro_do_corte(url: str) -> Passo:
    """Gravar no app que o vídeo está no ar: o único passo que, sem ação, o deixa repetir."""
    saida = f'Não envie de novo: no "⋯" do corte, use "Informar a URL publicada" com {url}.'
    return Passo("o app não gravou o link", saida)


class DepoisDoEnvio:
    """Roda os passos de um vídeo que já subiu e guarda os avisos dos que falharam."""

    def __init__(self, video: str) -> None:
        self._video = video
        self.avisos: list[str] = []

    async def tentar(self, passo: Passo, funcao: Callable[..., Any], *args: Any) -> Any:
        """O que `funcao` devolve, ou `None` com um aviso a mais. A síncrona sai do loop."""
        try:
            if inspect.iscoroutinefunction(funcao):
                return await funcao(*args)
            return await asyncio.to_thread(funcao, *args)
        except Exception as exc:  # noqa: BLE001 — o vídeo já subiu: nada aqui o derruba
            # O `HttpError` do Google por extenso traz a URL da chamada; o motivo basta.
            motivo = getattr(exc, "reason", "") or exc
            aviso = f"O {self._video} subiu, mas {passo.falta} ({motivo}). {passo.saida}"
            self.avisos.append(aviso)
            operational_error("YouTube", f"AVISO: {aviso}")
            return None


async def gravar_o_link(
    video: str, url: str, saida: str, gravar: Callable[..., Any], *args: Any
) -> list[str]:
    """`gravar(*args, url)` sem derrubar o item; devolve o aviso, se o app não conseguiu."""
    saida = f"Não envie de novo: já está em {url}. {saida}"
    depois = DepoisDoEnvio(video)
    await depois.tentar(Passo("o app não gravou o link", saida), gravar, *args, url)
    return depois.avisos


async def liberar_arquivos(corte_id: str) -> dict | None:
    """Solta a mídia que o corte publicado não usa mais, e diz o que saiu."""
    async with AsyncSessionLocal() as db:
        corte = await db.get(Corte, corte_id)
        if not corte:
            return None
        relatorio = await asyncio.to_thread(MediaRetentionService.aplicar_apos_upload, corte)
        await db.commit()
        return relatorio.to_dict()
