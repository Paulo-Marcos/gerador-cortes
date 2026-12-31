"""RN-92: guarda se a IA acertou em cada motivo da nota do bruto, e soma o acerto por IA.

O que se guarda é só o que o operador fez: abrir os motivos e marcar. O que o app deduz é
calculado na leitura, com o corte como está: voltar a editar o corte desfaz a dedução.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TypeVar

from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.compartilhado.provider_ia import provider_do_modelo
from app.domain.compartilhado.tempo_da_live import Trecho
from app.domain.corte.acerto_da_nota import Julgamento, indice_de_acerto, julgar
from app.domain.corte.arranjo_blocos import parse as parse_arranjo
from app.domain.corte.arranjo_blocos import reconciliar, segmentos_na_ordem
from app.domain.corte.avaliacao_bruto import rotulo_do_tipo
from app.domain.corte.ciclo_corte import CONTAM_NA_PUBLICACAO
from app.domain.corte.segment_calculator import normalizar_desvio
from app.models import AvaliacaoBruto, Corte
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

Vazio = TypeVar("Vazio", list, dict)


def desvios_do_corte(corte: Corte) -> list[dict]:
    return [normalizar_desvio(d) for d in _json(corte.desvios, list)]


def segmentos_do_corte(corte: Corte) -> list[dict]:
    """O que toca no corte como ele está agora, na ordem do arranjo de blocos (D-576)."""
    inicio, fim = float(corte.inicio_seg or 0.0), float(corte.fim_seg or 0.0)
    arranjo = reconciliar(parse_arranjo(corte.arranjo_blocos), inicio, fim)
    return segmentos_na_ordem(arranjo, inicio, fim, desvios_do_corte(corte))


def trechos_dos_segmentos(segmentos: list[dict]) -> list[Trecho]:
    return [(round(float(s["start"]), 3), round(float(s["end"]), 3)) for s in segmentos]


def motivos_julgados(
    registro: AvaliacaoBruto, corte: Corte | None, apontamentos: list[dict]
) -> list[dict]:
    """Os apontamentos da nota com o julgamento de cada um (RN-92)."""
    aprovado = corte is not None and corte.status in CONTAM_NA_PUBLICACAO
    pode_deduzir = aprovado and registro.aberta_em is not None
    return julgar(
        apontamentos,
        _json(registro.marcas_do_operador, dict),
        _json(registro.trechos, list),
        trechos_dos_segmentos(segmentos_do_corte(corte)) if corte and pode_deduzir else [],
        pode_deduzir=pode_deduzir,
    )


async def registrar_abertura(avaliacao_id: str) -> str:
    """O operador viu os motivos desta nota; vale a primeira vez. Devolve o corte dela."""
    async with AsyncSessionLocal() as db:
        registro = await _nota(db, avaliacao_id)
        _abrir(registro)
        await db.commit()
        return registro.corte_id


async def marcar_motivo(avaliacao_id: str, indice: int, julgamento: Julgamento | None) -> str:
    """Grava a marca do operador neste motivo; `None` a desfaz. Devolve o corte da nota."""
    async with AsyncSessionLocal() as db:
        registro = await _nota(db, avaliacao_id)
        if not 0 <= indice < len(_json(registro.apontamentos, list)):
            raise PedidoInvalido(f"Esta nota não tem o motivo {indice + 1}.")
        marcas = _json(registro.marcas_do_operador, dict)
        marcas.pop(str(indice), None)
        if julgamento:
            marcas[str(indice)] = julgamento
        registro.marcas_do_operador = json.dumps(marcas)
        _abrir(registro)
        await db.commit()
        return registro.corte_id


async def acerto_por_ia() -> list[dict]:
    """O índice do canal, com todas as notas que o operador abriu, e não só a última do corte."""
    async with AsyncSessionLocal() as db:
        consulta = (
            select(AvaliacaoBruto, Corte)
            .outerjoin(Corte, Corte.id == AvaliacaoBruto.corte_id)
            .where(AvaliacaoBruto.aberta_em.is_not(None))
            .options(
                load_only(
                    Corte.status,
                    Corte.inicio_seg,
                    Corte.fim_seg,
                    Corte.desvios,
                    Corte.arranjo_blocos,
                )
            )
        )
        notas = (await db.execute(consulta)).all()
        por_ia = indice_de_acerto(
            (ia, motivo)
            for nota, corte in notas
            if (ia := provider_do_modelo(nota.modelo))
            for motivo in motivos_julgados(nota, corte, _json(nota.apontamentos, list))
        )
    for ia in por_ia:
        ia["tipos"] = [{**t, "rotulo": rotulo_do_tipo(t["tipo"])} for t in ia["tipos"]]
    return por_ia


async def _nota(db: AsyncSession, avaliacao_id: str) -> AvaliacaoBruto:
    registro = await db.get(AvaliacaoBruto, avaliacao_id)
    if registro is None:
        raise NaoEncontrado("Esta nota do bruto não existe mais.")
    return registro


def _abrir(registro: AvaliacaoBruto) -> None:
    if registro.aberta_em is None:
        registro.aberta_em = datetime.now(UTC).replace(tzinfo=None)


def _json(bruto: str | None, tipo: type[Vazio]) -> Vazio:
    """Coluna JSON corrompida ou vazia vira `tipo` vazio."""
    try:
        dados = json.loads(bruto or "null")
    except (ValueError, TypeError):
        return tipo()
    return dados if isinstance(dados, tipo) else tipo()
