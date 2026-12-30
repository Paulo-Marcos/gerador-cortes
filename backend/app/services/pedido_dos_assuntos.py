"""RN-75: o que o editor mostra do mapa de assuntos, e o pedido para gerá-lo.

A live nova ganha o mapa pela cadeia. O pedido é da antiga, que não o tem, e da que
falhou. Nunca refaz o mapa que existe, e dois pedidos ao mesmo tempo contam como um.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.core.tarefas_ativas import NOME_DOS_ASSUNTOS
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado
from app.domain.projeto import cadeia_da_analise as dominio_da_cadeia
from app.domain.projeto.cadeia_da_analise import ASSUNTOS
from app.domain.projeto.retomada_da_live import tem_transcricao_gravada
from app.models import AssuntoDaLive, Projeto
from app.services import assuntos_da_live, cadeia_da_analise
from app.services.canal import ia_por_etapa
from app.services.ciclo_de_vida import live_a_analisar
from app.services.tasks import fire_and_forget
from sqlalchemy import func, select

# "indisponivel": vídeo montado (RN-69) ou live sem transcrição; a tela não mostra nada.
SituacaoDoMapa = Literal["pronto", "gerando", "na_fila", "falhou", "sem_mapa", "indisponivel"]

# Só memória, como a própria chamada: reiniciar o backend devolve o "Gerar assuntos".
_gerando: set[str] = set()
_falhas: dict[str, str] = {}


@dataclass(frozen=True)
class MapaDeAssuntos:
    situacao: SituacaoDoMapa
    motivo: str
    assuntos: Sequence[AssuntoDaLive]


async def ler(projeto_id: str) -> MapaDeAssuntos:
    async with AsyncSessionLocal() as db:
        # Só o começo da transcrição, que tem megabytes: basta para saber se ela existe.
        comeco = func.substr(func.trim(Projeto.transcricao_raw), 1, 16)
        linha = await db.execute(
            select(Projeto.montagem, Projeto.cadeia_da_analise, comeco).where(
                Projeto.id == projeto_id
            )
        )
        lida = linha.one_or_none()
        assuntos = await db.scalars(
            select(AssuntoDaLive)
            .where(AssuntoDaLive.projeto_id == projeto_id)
            .order_by(AssuntoDaLive.inicio_seg)
        )
        mapa = list(assuntos)
    if lida is None:
        raise NaoEncontrado("Projeto não encontrado")
    if mapa:
        return MapaDeAssuntos("pronto", "", mapa)
    montagem, cadeia, transcricao = lida
    if montagem is not None or not tem_transcricao_gravada(transcricao):
        return MapaDeAssuntos("indisponivel", "", [])
    return MapaDeAssuntos(*_sem_mapa(projeto_id, dominio_da_cadeia.ler(cadeia)), [])


def _sem_mapa(
    projeto_id: str, cadeia: dominio_da_cadeia.Cadeia | None
) -> tuple[SituacaoDoMapa, str]:
    passo = cadeia_da_analise.andamento(projeto_id)
    if projeto_id in _gerando or (passo is not None and passo.etapa == ASSUNTOS):
        return "gerando", ""
    if passo is not None and cadeia is not None and cadeia.vai_separar_assuntos:
        return "na_fila", ""
    motivo = _falhas.get(projeto_id) or (cadeia.falhas.get(ASSUNTOS) if cadeia else None)
    return ("falhou", motivo) if motivo else ("sem_mapa", "")


async def pedir(projeto_id: str) -> None:
    """O "Gerar assuntos" e o "Tentar de novo" do editor: roda em segundo plano."""
    if projeto_id in _gerando:
        return
    cadeia_da_analise.recusar_se_ha_analise(projeto_id)
    # Toma o lugar antes da primeira espera: dois cliques não passam juntos.
    _gerando.add(projeto_id)
    try:
        async with AsyncSessionLocal() as db:
            projeto = await live_a_analisar(db, projeto_id)
            if projeto is None:
                raise NaoEncontrado("Projeto não encontrado")
            assuntos_da_live.exigir_transcricao(projeto)
    except BaseException:
        _gerando.discard(projeto_id)
        raise
    _falhas.pop(projeto_id, None)
    tarefa = fire_and_forget(_gerar(projeto_id), name=f"{NOME_DOS_ASSUNTOS}{projeto_id[:8]}")
    # No callback, e não num `finally`: cancelada antes de começar, a tarefa não passa por ele.
    tarefa.add_done_callback(lambda _t: _gerando.discard(projeto_id))


async def _gerar(projeto_id: str) -> None:
    try:
        await assuntos_da_live.gerar(projeto_id, ia_por_etapa.ler().dos_assuntos)
    except Exception as erro:
        _falhas[projeto_id] = str(erro) or type(erro).__name__
        raise
