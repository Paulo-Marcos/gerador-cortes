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
"""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path

from app.core.channel_paths import projetos_dir
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado
from app.domain.corte.faixa_de_quadros import PlanoDaFaixa, planejar_faixa
from app.infrastructure.quadros_da_faixa import extrair_faixa_de_quadros
from app.models import Corte, Projeto
from app.services.media_proxy import MediaProxyService, _KeyedLocks

logger = logging.getLogger(__name__)

# A versão é o hash curto da janela e do plano: só ela entra no nome do arquivo que a
# rota serve, e por isso só passa se tiver exatamente este formato.
_FORMATO_DA_VERSAO = re.compile(r"[0-9a-f]{10}")

_locks = _KeyedLocks()


def _versao_da_faixa(inicio_seg: float, fim_seg: float, plano: PlanoDaFaixa) -> str:
    assinatura = f"{inicio_seg}_{fim_seg}_{plano.quantidade}_{plano.largura}x{plano.altura}_v1"
    return hashlib.md5(assinatura.encode()).hexdigest()[:10]


def _caminho_do_sprite(projeto_id: str, corte_id: str, versao: str) -> Path:
    return projetos_dir() / projeto_id / "proxies" / f"quadros_{corte_id}_{versao}.jpg"


def _apagar_faixas_antigas(sprite: Path, corte_id: str) -> None:
    """A faixa de antes da borda nova não serve a mais ninguém."""
    for antiga in sprite.parent.glob(f"quadros_{corte_id}_*.jpg"):
        if antiga != sprite:
            antiga.unlink(missing_ok=True)


async def _janela_do_corte(corte_id: str) -> tuple[str, str, float, float]:
    """O projeto, a live e a janela (início, fim) da onda deste corte."""
    async with AsyncSessionLocal() as db:
        corte = await db.get(Corte, corte_id)
        if not corte:
            raise NaoEncontrado("Corte não encontrado")
        projeto = await db.get(Projeto, corte.projeto_id)
        if not projeto:
            raise NaoEncontrado("Projeto não encontrado")
        inicio, fim = MediaProxyService._calcular_janela_proxy(corte, projeto)
        try:
            video = MediaProxyService._resolver_video_path(projeto)
        except ValueError as exc:
            raise NaoEncontrado(str(exc)) from exc
        return projeto.id, video, inicio, fim


async def obter_faixa_de_quadros(corte_id: str) -> dict:
    """O que a tela precisa para desenhar a faixa, extraindo o sprite se ainda não houver."""
    projeto_id, video, inicio, fim = await _janela_do_corte(corte_id)
    duracao = fim - inicio
    plano = planejar_faixa(duracao)
    versao = _versao_da_faixa(inicio, fim, plano)
    sprite = _caminho_do_sprite(projeto_id, corte_id, versao)

    if not sprite.is_file():
        async with _locks.get(corte_id):
            if not sprite.is_file():
                sprite.parent.mkdir(parents=True, exist_ok=True)
                await extrair_faixa_de_quadros(
                    video,
                    inicio,
                    duracao,
                    quantidade=plano.quantidade,
                    largura=plano.largura,
                    altura=plano.altura,
                    destino=sprite,
                )
                _apagar_faixas_antigas(sprite, corte_id)
                logger.info(
                    "[FaixaDeQuadros] %s quadros para o corte %s", plano.quantidade, corte_id[:8]
                )

    return {
        "corte_id": corte_id,
        "versao": versao,
        "offset_sec": inicio,
        "duracao_seg": duracao,
        "quantidade": plano.quantidade,
        "passo_seg": plano.passo_seg,
        "largura_quadro": plano.largura,
        "altura_quadro": plano.altura,
    }


async def caminho_da_imagem(corte_id: str, versao: str) -> Path:
    """O sprite já extraído desta versão. Versão fora do formato nunca vira caminho."""
    if not _FORMATO_DA_VERSAO.fullmatch(versao):
        raise NaoEncontrado("Faixa de quadros não encontrada")
    async with AsyncSessionLocal() as db:
        corte = await db.get(Corte, corte_id)
        if not corte:
            raise NaoEncontrado("Corte não encontrado")
        projeto_id = corte.projeto_id
    sprite = _caminho_do_sprite(projeto_id, corte_id, versao)
    if not sprite.is_file():
        raise NaoEncontrado("Faixa de quadros não encontrada")
    return sprite
