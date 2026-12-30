"""O ajuste de sincronia do short: o que a tela lê, o que ela grava e o render (RN-88).

O manual vence sempre. Sem ele vale o automático, que sai da medida da live
(`domain/short/sincronia_automatica`) e só entra no vídeo que for renderizado: o que já está
pronto não muda.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Concatenate, ParamSpec

from app.core.channel_paths import resolver_do_projeto
from app.core.logging import operational_error, operational_info
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado
from app.domain.projeto.sincronia_da_live import (
    converter_caixa_em_pixels,
    falta_confirmar_o_atraso,
    ler_degraus,
)
from app.domain.short.formato_video import Resolucao
from app.domain.short.sincronia_automatica import (
    PlanoAutomatico,
    Situacao,
    TrechoDoBruto,
    planejar,
)
from app.domain.short.sincronia_do_short import ATRASO_MAXIMO_MS, validar
from app.infrastructure import trechos_do_bruto
from app.infrastructure.render.imagem_adiantada import ImagemAdiantada
from app.infrastructure.render.imagem_do_short import mover_a_imagem
from app.models import Corte, Projeto, Short, StatusShort
from app.services.fala_do_bruto import bruto_em_disco
from app.services.shorts_do_bruto import janelas_de, ler_bruto
from app.services.shorts_progress import ShortsProgress
from app.services.sincronia_da_live import obter_medida_em_dia
from app.services.sincronia_do_bruto import (
    ler_partes_do_corte,
    listar_atrasos_da_webcam,
    obter_recortes_das_camadas,
)
from app.services.sincronia_por_parte import _em_fracoes, _ler_medida
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

P = ParamSpec("P")

_MEDINDO = "Medindo a sincronia da live (só na primeira vez)"


@dataclass(frozen=True)
class ImagemDoShort:
    """O ajuste pronto para o render, com os pedaços no tempo do bruto."""

    pedacos: tuple[ImagemAdiantada, ...] = ()
    # O que o vídeo guarda de como saiu (`Short.sincronia_do_video`).
    registro: str = ""

    def mover(
        self, construir: Callable[Concatenate[Path, P], list[str]]
    ) -> Callable[Concatenate[Path, P], list[str]]:
        """O construtor do comando de recorte, já com a imagem no lugar."""

        def construir_movido(bruto: Path, *args: P.args, **opcoes: P.kwargs) -> list[str]:
            inicio = float(str(opcoes["inicio_seg"]))
            fim = inicio + float(str(opcoes["duracao_seg"]))
            dentro = tuple(
                replace(p, inicio_seg=max(p.inicio_seg, inicio), fim_seg=min(p.fim_seg, fim))
                for p in self.pedacos
                if p.inicio_seg < fim and p.fim_seg > inicio
            )
            return mover_a_imagem(construir(bruto, *args, **opcoes), bruto, (inicio, fim), dentro)

        return construir_movido


async def medir_a_live_se_preciso(short_id: str) -> None:
    """Mede a live deste short se o ajuste automático for precisar e ela não estiver medida.

    São minutos, uma vez por live. Falhar não derruba o render: o short sai como o bruto está,
    e a tela diz o motivo.
    """
    try:
        async with AsyncSessionLocal() as db:
            short, corte, projeto = await _ler(db, short_id)
        video = _video_da_live(projeto)
        if short.sincronia_ms is not None or video is None:
            return
        if _planejar(short, corte, projeto, None).situacao is not Situacao.SEM_MEDIDA:
            return  # outro motivo já decide, e a medida não mudaria nada
        await obter_medida_em_dia(
            projeto.id, video, ao_medir=lambda: ShortsProgress.na_fila(short_id, _MEDINDO)
        )
    except Exception as exc:  # noqa: BLE001 — sem a medida, o short sai como sempre
        operational_error("SINCRONIA", f"short {short_id[:8]} sem ajuste automático: {exc}")


async def preparar_imagem(db: AsyncSession, short_id: str, bruto: Resolucao) -> ImagemDoShort:
    """O ajuste com que este short sai."""
    short, corte, projeto = await _ler(db, short_id)
    plano = _planejar(short, corte, projeto, _ler_medida(projeto))
    if plano.situacao is Situacao.SEM_MEDIDA:
        # Com a live em disco, `medir_a_live_se_preciso` acabou de tentar.
        plano = PlanoAutomatico(Situacao.FALHOU)
    aplicados = _o_que_se_aplica(short, plano)
    registro = json.dumps(_descrever_como_sai(short, plano, aplicados))
    if not aplicados:
        return ImagemDoShort((), registro)
    modo = _nome_do_modo(short)
    webcam = obter_recortes_das_camadas(corte, projeto)["webcam"]
    toda = modo == "manual" and short.sincronia_alvo == "imagem"
    caixa = None if toda else converter_caixa_em_pixels(webcam, bruto.largura, bruto.altura)
    operational_info("SINCRONIA", f"short {short_id[:8]}: {modo}, {aplicados[0][2]:+d} ms")
    return ImagemDoShort(
        tuple(ImagemAdiantada(ini, fim, ms, caixa) for ini, fim, ms in aplicados), registro
    )


def _video_da_live(projeto: Projeto) -> Path | None:
    if not projeto.arquivo_video_path:
        return None
    video = resolver_do_projeto(projeto.arquivo_video_path, projeto.id)
    return video if video.is_file() else None


def _planejar(
    short: Short, corte: Corte, projeto: Projeto, medida: dict[str, Any] | None
) -> PlanoAutomatico:
    """O automático deste short com o que se sabe agora, sem medir nada."""
    bruto = bruto_em_disco(corte.arquivo_clip_path, corte.projeto_id)
    if bruto is None:
        return PlanoAutomatico(Situacao.SEM_BRUTO)
    trechos = trechos_do_bruto.ler_trechos(bruto)
    if not trechos:
        return PlanoAutomatico(Situacao.BRUTO_SEM_REGISTRO)
    ajuste_do_som = trechos_do_bruto.ler_audio_offset_ms(bruto)
    if (corte.audio_offset_ms or 0) if ajuste_do_som is None else ajuste_do_som:
        # Ele acertou o corte de ouvido, e esse número já traz o atraso inteiro da câmera.
        return PlanoAutomatico(Situacao.AJUSTADO_NO_CORTE)
    degraus = []
    if projeto.video_montado:
        medidos = _atrasos_da_montagem(projeto, trechos)
    elif medida is None or falta_confirmar_o_atraso(medida["camadas"]["webcam"]):
        # A medida antiga que desconfia da live inteira e não confirma daria a conta errada.
        return PlanoAutomatico(_sem_medida(projeto))
    elif not medida["camadas"]["webcam"]["conclusiva"]:
        return PlanoAutomatico(Situacao.SEM_SINAL)
    else:
        webcam = medida["camadas"]["webcam"]
        degraus = ler_degraus(webcam["degraus"])
        inteira = int(webcam.get("atraso_da_live_ms") or 0)
        medidos = [(d, inteira) for d in listar_atrasos_da_webcam(medida, trechos)]
    aplicada = trechos_do_bruto.ler_sincronia(bruto)
    partes = [(p.inicio_seg, p.fim_seg) for p in ler_partes_do_corte(corte)]
    partes += [(p["inicio_seg"], p["fim_seg"]) for p in (aplicada.partes if aplicada else [])]
    return planejar(
        janelas_de(short),
        [TrechoDoBruto(i, f, *m) for (i, f), m in zip(trechos, medidos, strict=True)],
        degraus=degraus,
        corrigidos=[(i, f) for i, f in aplicada.webcam] if aplicada else None,
        corrigidos_ms=aplicada.webcam_ms if aplicada else None,
        do_operador=partes,
    )


def _sem_medida(projeto: Projeto) -> Situacao:
    return Situacao.SEM_MEDIDA if _video_da_live(projeto) else Situacao.SEM_LIVE


def _atrasos_da_montagem(
    projeto: Projeto, trechos: list[tuple[float, float]]
) -> list[tuple[int, int]]:
    """No vídeo montado a emenda já corrigiu os degraus; sobra o atraso da live de cada passagem."""
    atrasadas = projeto.video_montado.webcam_atrasada if projeto.video_montado else []
    return [
        (0, next((ms for de, ate, ms in atrasadas if de <= (ini + fim) / 2 < ate), 0))
        for ini, fim in trechos
    ]


def _o_que_se_aplica(short: Short, plano: PlanoAutomatico) -> list[tuple[float, float, int]]:
    """(início, fim, ms) no tempo do bruto. O manual vale no short inteiro."""
    if short.sincronia_ms is None:
        return [(p.inicio_seg, p.fim_seg, p.atraso_ms) for p in plano.pedacos]
    if not short.sincronia_ms:
        return []
    return [(ini, fim, short.sincronia_ms) for ini, fim in janelas_de(short)]


def _nome_do_modo(short: Short) -> str:
    if short.sincronia_ms is None:
        return "automatico"
    return "manual" if short.sincronia_ms else "como_esta"


def _descrever_como_sai(
    short: Short, plano: PlanoAutomatico, aplicados: list[tuple[float, float, int]]
) -> dict[str, Any]:
    manual = short.sincronia_ms is not None
    return {
        "modo": _nome_do_modo(short),
        "alvo": short.sincronia_alvo if manual else "webcam",
        "situacao": "" if manual else plano.situacao.value,
        "atraso_ms": max((ms for _, _, ms in aplicados), key=abs, default=0),
        "pedacos": aplicados,
        "conferencia": None,
    }


async def obter_ajuste(short_id: str) -> dict[str, Any]:
    async with AsyncSessionLocal() as db:
        short, corte, projeto = await _ler(db, short_id)
        return await _responder(db, short, corte, projeto)


async def ajustar(short_id: str, atraso_ms: int | None, alvo: str) -> dict[str, Any]:
    """Grava a decisão do operador. Repetir o mesmo valor é dizer "conferi neste bruto"."""
    sincronia = validar(atraso_ms, alvo)
    async with AsyncSessionLocal() as db, db.begin():
        short, corte, projeto = await _ler(db, short_id)
        short.sincronia_ms, short.sincronia_alvo = sincronia.atraso_ms, sincronia.alvo
        short.sincronia_no_bruto = "" if atraso_ms is None else ler_bruto(short, corte)
        short.sincronia_levada = False
        return await _responder(db, short, corte, projeto)


async def _responder(
    db: AsyncSession, short: Short, corte: Corte, projeto: Projeto
) -> dict[str, Any]:
    quer = {(short.sincronia_alvo, short.sincronia_ms)} if short.sincronia_ms else set()
    mudam = [o for o in await _ler_outros(db, short) if _aceita(o, short)]
    return {
        **_descrever(short, corte, projeto),
        "outros": {
            "mudam": len(mudam),
            "renderizados": sum(
                bool(o.arquivo_short_path) and _quanto_anda(ler_do_video(o)) != quer for o in mudam
            ),
        },
    }


def _foi_acertado(short: Short) -> bool:
    """O operador decidiu neste short, e não em outro do corte."""
    return short.sincronia_ms is not None and not short.sincronia_levada


def _aceita(outro: Short, short: Short) -> bool:
    """Levar o ajuste de `short` mudaria `outro`."""
    igual = (outro.sincronia_ms, outro.sincronia_alvo) == (
        short.sincronia_ms,
        short.sincronia_alvo,
    )
    return not _foi_acertado(outro) and not igual


async def _ler_outros(db: AsyncSession, short: Short) -> list[Short]:
    """Os outros shorts do corte que ainda valem."""
    outros = await db.scalars(
        select(Short).where(
            Short.corte_id == short.corte_id,
            Short.id != short.id,
            Short.status != StatusShort.REJEITADO,
        )
    )
    return list(outros)


async def levar_aos_outros(short_id: str) -> dict[str, int]:
    """Usa a decisão deste short nos outros do corte. O que já foi acertado à mão fica."""
    async with AsyncSessionLocal() as db, db.begin():
        short, _, _ = await _ler(db, short_id)
        mudados = mantidos = 0
        for outro in await _ler_outros(db, short):
            if not _aceita(outro, short):
                mantidos += _foi_acertado(outro)
                continue
            mudados += 1
            outro.sincronia_ms, outro.sincronia_alvo = short.sincronia_ms, short.sincronia_alvo
            outro.sincronia_no_bruto = short.sincronia_no_bruto
            outro.sincronia_levada = True
        return {"mudados": mudados, "mantidos": mantidos}


async def _ler(db: AsyncSession, short_id: str) -> tuple[Short, Corte, Projeto]:
    short = await db.get(Short, short_id)
    if short is None:
        raise NaoEncontrado(f"Short {short_id!r} não encontrado")
    corte = await db.get_one(Corte, short.corte_id)
    return short, corte, await db.get_one(Projeto, corte.projeto_id)


def ler_do_video(short: Short) -> dict[str, Any] | None:
    """Com que ajuste o vídeo pronto saiu; `None` = vídeo de antes desta coluna, sem nenhum."""
    try:
        return json.loads(short.sincronia_do_video or "null")
    except ValueError:
        return None


def _descrever(short: Short, corte: Corte, projeto: Projeto) -> dict[str, Any]:
    plano = _planejar(short, corte, projeto, _ler_medida(projeto))
    agora = _descrever_como_sai(short, plano, _o_que_se_aplica(short, plano))
    do_video = ler_do_video(short) if short.arquivo_short_path else None
    return {
        "modo": agora["modo"],
        "atraso_ms": short.sincronia_ms,
        "alvo": short.sincronia_alvo,
        "maximo_ms": ATRASO_MAXIMO_MS,
        "automatico": {
            "situacao": plano.situacao.value,
            "atraso_ms": plano.atraso_ms,
            "pedacos": [asdict(p) for p in plano.pedacos],
        },
        "caixa_da_webcam": _em_fracoes(obter_recortes_das_camadas(corte, projeto)["webcam"]),
        # O ajuste é a soma sobre o que o bruto mostrava: outro bruto pode já vir corrigido.
        "bruto_mudou": bool(short.sincronia_ms)
        and short.sincronia_no_bruto != ler_bruto(short, corte),
        "video": do_video,
        # Sem o bruto não se sabe o que o automático faria, nem dá para renderizar de novo.
        "video_desatualizado": bool(short.arquivo_short_path)
        and not (agora["modo"] == "automatico" and plano.situacao is Situacao.SEM_BRUTO)
        and _quanto_anda(do_video) != _quanto_anda(agora),
    }


def _quanto_anda(ajuste: dict[str, Any] | None) -> set[tuple[str, int]]:
    """O que se vê no vídeo: sem deslocamento, tanto faz de quem foi a decisão."""
    return {(ajuste["alvo"], ms) for _, _, ms in ajuste["pedacos"]} if ajuste else set()
