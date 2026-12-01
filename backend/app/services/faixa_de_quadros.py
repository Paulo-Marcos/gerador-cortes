"""A filmstrip do editor: o sprite de quadros da janela do corte, em cache (D-1159).

## A mesma janela da onda

A onda do editor desenha o PROXY de áudio, que é o corte com o respiro antes e
depois (`MediaProxyService._calcular_janela_proxy`, D-451). A faixa tira os quadros
dessa mesma janela, da mesma conta: se as duas divergissem, o quadro apareceria
deslocado do som, e o operador cortaria olhando uma imagem que não é a daquele
instante. A tela casa quadro e tempo por `offset_sec + indice * passo_seg`.

## Preguiçosa, única e fora do event loop

Nada é extraído até a tela pedir. O primeiro pedido roda o ffmpeg (só quadros-chave,
em thread, com limite de tempo: `infrastructure/quadros_da_faixa`); os seguintes leem
o arquivo. Pedidos ao mesmo tempo para o mesmo corte esperam o primeiro, como a onda
faz (`_KeyedLocks`), em vez de rodar dois ffmpeg sobre a mesma live.

## O cache segue a borda

O nome do sprite leva a janela e o plano (`versao`). Mexeu na borda do corte, a
janela muda, a versão muda e a faixa é extraída de novo; a antiga sai do disco. Mora
em `proxies/`, o cache regerável que o Limpar já apaga inteiro (`media_retention`).

## O caminho sai só do banco

Nada do pedido vira caminho: os ids são os do corte lido no banco, e a versão é a que
a janela atual dá. A versão pedida só é comparada com ela (a auditoria da D-1159
mostrou que uma regex na versão pedida deixava a travessia de pasta a um teste
fraco de distância, e o CodeQL não a reconhece como saneamento).
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

from app.core.channel_paths import projetos_dir
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, ServicoExternoFalhou
from app.domain.corte.faixa_de_quadros import PlanoDaFaixa, planejar_faixa
from app.infrastructure.quadros_da_faixa import extrair_faixa_de_quadros
from app.models import Corte, Projeto
from app.services.media_proxy import MediaProxyService, _KeyedLocks

logger = logging.getLogger(__name__)

_locks = _KeyedLocks()


@dataclass(frozen=True)
class _FaixaDoCorte:
    """A faixa da janela atual do corte, com os ids lidos no banco."""

    corte_id: str
    projeto_id: str
    inicio: float
    fim: float
    plano: PlanoDaFaixa

    @property
    def duracao(self) -> float:
        return self.fim - self.inicio

    @property
    def versao(self) -> str:
        plano = self.plano
        assinatura = (
            f"{self.inicio}_{self.fim}_{plano.quantidade}_{plano.largura}x{plano.altura}_v1"
        )
        return hashlib.md5(assinatura.encode()).hexdigest()[:10]

    @property
    def sprite(self) -> Path:
        pasta = projetos_dir() / self.projeto_id / "proxies"
        return pasta / f"quadros_{self.corte_id}_{self.versao}.jpg"


def _apagar_faixas_antigas(faixa: _FaixaDoCorte) -> None:
    """A faixa de antes da borda nova não serve a mais ninguém. Apagar é faxina: no
    Windows um arquivo aberto por outro processo recusa, e a nova já está pronta."""
    for antiga in faixa.sprite.parent.glob(f"quadros_{faixa.corte_id}_*.jpg"):
        if antiga == faixa.sprite:
            continue
        try:
            antiga.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning(
                "[FaixaDeQuadros] faixa antiga ficou no disco (%s): %s", antiga.name, exc
            )


async def _ler_faixa_do_corte(corte_id: str) -> tuple[_FaixaDoCorte, Projeto]:
    """A faixa da janela da onda deste corte e o projeto dele."""
    async with AsyncSessionLocal() as db:
        corte = await db.get(Corte, corte_id)
        if not corte:
            raise NaoEncontrado("Corte não encontrado")
        projeto = await db.get(Projeto, corte.projeto_id)
        if not projeto:
            raise NaoEncontrado("Projeto não encontrado")
        inicio, fim = MediaProxyService._calcular_janela_proxy(corte, projeto)
        faixa = _FaixaDoCorte(corte.id, projeto.id, inicio, fim, planejar_faixa(fim - inicio))
        return faixa, projeto


async def _extrair(faixa: _FaixaDoCorte, video: str) -> None:
    faixa.sprite.parent.mkdir(parents=True, exist_ok=True)
    plano = faixa.plano
    try:
        await extrair_faixa_de_quadros(
            video,
            faixa.inicio,
            faixa.duracao,
            quantidade=plano.quantidade,
            largura=plano.largura,
            altura=plano.altura,
            destino=faixa.sprite,
        )
    except RuntimeError as exc:
        # Live truncada, ainda sendo escrita, sem vídeo: condição do arquivo, que a
        # tela mostra com o motivo, e não erro nosso.
        raise ServicoExternoFalhou(str(exc)) from exc
    _apagar_faixas_antigas(faixa)
    logger.info("[FaixaDeQuadros] %s quadros para o corte %s", plano.quantidade, faixa.corte_id[:8])


async def obter_faixa_de_quadros(corte_id: str) -> dict:
    """O que a tela precisa para desenhar a faixa, extraindo o sprite se ainda não houver."""
    faixa, projeto = await _ler_faixa_do_corte(corte_id)
    try:
        video = MediaProxyService._resolver_video_path(projeto)
    except ValueError as exc:
        raise NaoEncontrado(str(exc)) from exc

    if not faixa.sprite.is_file():
        async with _locks.get(faixa.corte_id):
            if not faixa.sprite.is_file():
                await _extrair(faixa, video)

    return {
        "corte_id": faixa.corte_id,
        "versao": faixa.versao,
        "offset_sec": faixa.inicio,
        "duracao_seg": faixa.duracao,
        "quantidade": faixa.plano.quantidade,
        "passo_seg": faixa.plano.passo_seg,
        "largura_quadro": faixa.plano.largura,
        "altura_quadro": faixa.plano.altura,
    }


async def caminho_da_imagem(corte_id: str, versao: str) -> Path:
    """O sprite da janela atual, se é dele que a tela pede. Outra versão: não há."""
    faixa, _ = await _ler_faixa_do_corte(corte_id)
    if versao != faixa.versao or not faixa.sprite.is_file():
        raise NaoEncontrado("Faixa de quadros não encontrada")
    return faixa.sprite
