"""Prepara a correção da webcam atrasada para o bruto do corte (D-1330, RN-56).

O computador do streamer fica lento e a câmera passa a chegar atrasada em relação à
voz, enquanto a tela segue certa. A medida é da live (`sincronia_da_live`); aqui ela
vira um atraso por trecho do corte, dividido onde a câmera engasga no meio dele, que o
bruto usa ao cortar cada part. Render, grade e shorts partem do bruto e herdam a correção.

Decidido em 22/12/2026: o sistema aplica sozinho. Só a WEBCAM: o degrau
medido na tela pode ser da própria entrevista exibida, e quem decide sobre ele é o
operador (D-1331).

A parte que o operador ajustou à mão (RN-64) vence a automática no intervalo dela e vale
também com o ajuste do corte inteiro, que desliga só a automática.
"""

from __future__ import annotations

from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from app.core.logging import operational_error, operational_info
from app.domain.corte.sincronia_por_parte import (
    Alvo,
    ParteDaSincronia,
    Pedaco,
    ler_partes,
    planejar_trecho,
    recortar_nos_trechos,
    recortar_partes,
)
from app.domain.corte.youtube_layout import resolver_layout_em_cascata
from app.domain.projeto.correcao_da_webcam import PedacoDaCorrecao, dividir_na_virada
from app.domain.projeto.sincronia_da_live import (
    converter_caixa_em_pixels,
    ler_degraus,
    obter_atraso_no_instante,
)
from app.infrastructure import trechos_do_bruto
from app.infrastructure.ffmpeg_runner import probe_resolucao
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam
from app.infrastructure.render.imagem_adiantada import Caixa, ImagemAdiantada
from app.infrastructure.trechos_do_bruto import SincroniaAplicada
from app.models import Corte, Projeto
from app.services.app_settings import AppSettingsService
from app.services.bruto_progress import BrutoProgress
from app.services.sincronia_da_live import obter_medida_em_dia


async def preparar_remendo_da_webcam(
    corte: Corte, projeto: Projeto, video: Path, segmentos: list[tuple[float, float]]
) -> RemendoDaWebcam | None:
    """O remendo do corte, ou `None` quando não há o que corrigir.

    Falhar aqui não derruba o bruto: ele sai como sairia antes, e o motivo vai para o log.
    """
    # O operador sincronizou este corte de ouvido, movendo a voz. O editor toca a live
    # ORIGINAL, sem esta correção, então o número dele já traz o atraso inteiro da câmera,
    # mesmo quando veio depois de um bruto corrigido. Somar os dois corrigiria em dobro.
    # A parte ajustada à mão (RN-64) já desconta o ajuste do corte inteiro.
    partes = ler_partes_do_corte(corte)
    if (int(corte.audio_offset_ms or 0) != 0 and not partes) or not video.is_file():
        return None
    medicao = "concluido"
    try:
        return await _montar(corte, projeto, video, segmentos, partes)
    except Exception as exc:  # noqa: BLE001 — etapa não-fatal: não derruba o bruto
        medicao = "erro"
        operational_error("SINCRONIA", f"corte {corte.id[:8]} sem correção da webcam: {exc}")
        return None
    finally:
        BrutoProgress.marcar(corte.id, "sincronia", medicao)
        BrutoProgress.marcar(corte.id, "render", "rodando")


def ler_partes_do_corte(corte: Corte) -> list[ParteDaSincronia]:
    return ler_partes(getattr(corte, "sincronia_por_parte", None))


async def _montar(
    corte: Corte,
    projeto: Projeto,
    video: Path,
    segmentos: list[tuple[float, float]],
    partes: list[ParteDaSincronia],
) -> RemendoDaWebcam | None:
    ajuste_inteiro_ms = int(corte.audio_offset_ms or 0)
    automatica = _sem_correcao(segmentos)
    if ajuste_inteiro_ms == 0:
        automatica = await _obter_correcao_medida(corte, video, segmentos, tolerar=bool(partes))
    corrigidos = [p.atraso_ms for pedacos in automatica for p in pedacos if p.atraso_ms]
    if not corrigidos and not partes:
        return None
    resolucao = await probe_resolucao(video)
    if not resolucao:
        return None
    # O atraso é da câmera; o lugar dela é o que o layout deste corte disser.
    recortes = obter_recortes_das_camadas(corte, projeto)
    caixas: dict[Alvo, Caixa | None] = {
        "webcam": converter_caixa_em_pixels(recortes["webcam"], *resolucao),
        "tela": converter_caixa_em_pixels(recortes["tela"], *resolucao),
        "imagem": None,
    }
    remendo = RemendoDaWebcam(
        converter_caixa_em_pixels(recortes["webcam"], *resolucao),
        tuple(_obter_o_do_meio(pedacos) for pedacos in automatica),
        _compor_por_parte(automatica, partes, ajuste_inteiro_ms, caixas),
        automatica if any(len(pedacos) > 1 for pedacos in automatica) else (),
    )
    if partes:
        operational_info(
            "SINCRONIA", f"corte {corte.id[:8]}: {len(partes)} parte(s) ajustada(s) à mão"
        )
    if corrigidos:
        trechos = sum(any(p.atraso_ms for p in pedacos) for pedacos in automatica)
        operational_info(
            "SINCRONIA",
            f"corte {corte.id[:8]}: webcam corrigida em {trechos} de {len(segmentos)} "
            f"trechos ({min(corrigidos):+d} a {max(corrigidos):+d} ms)",
        )
    return remendo


def _sem_correcao(segmentos: list[tuple[float, float]]) -> tuple[tuple[PedacoDaCorrecao, ...], ...]:
    return tuple((PedacoDaCorrecao(ini, fim, 0),) for ini, fim in segmentos)


def _obter_o_do_meio(pedacos: tuple[PedacoDaCorrecao, ...]) -> int:
    meio = (pedacos[0].inicio_seg + pedacos[-1].fim_seg) / 2
    return next(p.atraso_ms for p in pedacos if meio < p.fim_seg)


async def _obter_correcao_medida(
    corte: Corte, video: Path, segmentos: list[tuple[float, float]], *, tolerar: bool
) -> tuple[tuple[PedacoDaCorrecao, ...], ...]:
    """A correção automática de cada trecho. `tolerar`: a medição que falha não leva junto
    a parte que o operador ajustou à mão."""
    try:
        medida = await obter_medida_em_dia(
            corte.projeto_id,
            video,
            ao_medir=lambda: BrutoProgress.comecar_a_medir_sincronia(corte.id),
        )
    except Exception as exc:  # noqa: BLE001 — sem parte à mão, quem trata é o chamador
        if not tolerar:
            raise
        operational_error("SINCRONIA", f"corte {corte.id[:8]} só com o ajuste à mão: {exc}")
        return _sem_correcao(segmentos)
    if medida is None:
        return _sem_correcao(segmentos)
    return listar_correcao_da_webcam(medida, segmentos)


def listar_correcao_da_webcam(
    medida: dict[str, Any], segmentos: list[tuple[float, float]], *, com_a_live_inteira: bool = True
) -> tuple[tuple[PedacoDaCorrecao, ...], ...]:
    """O que o bruto corrige sozinho em cada trecho (RN-56), em pedaços que o cobrem todo.

    `com_a_live_inteira=False`: só os degraus. É o que fica se o operador recusa a correção da
    live inteira.
    """
    webcam = medida["camadas"]["webcam"]
    degraus = ler_degraus(webcam["degraus"]) if webcam["conclusiva"] else []
    inteira = int(webcam.get("atraso_da_live_ms") or 0) if com_a_live_inteira else 0
    return tuple(dividir_na_virada(segmento, degraus, inteira) for segmento in segmentos)


def listar_atrasos_da_webcam(
    medida: dict[str, Any], segmentos: list[tuple[float, float]]
) -> tuple[int, ...]:
    """O que o bruto de antes de 30/12/2026 corrigia: só o degrau, e um valor por trecho.

    O registro dele não guarda quanto a imagem andou, e o short (RN-88) precisa saber.
    """
    webcam = medida["camadas"]["webcam"]
    degraus = ler_degraus(webcam["degraus"]) if webcam["conclusiva"] else []
    # O meio do trecho decide: a part inteira anda junto.
    atrasos = (obter_atraso_no_instante(degraus, (ini + fim) / 2) for ini, fim in segmentos)
    # Webcam adiantada no zero da live: não há imagem de antes, e o trecho sai como está.
    # Decidido aqui para o registro do bruto e a tela não o contarem como corrigido.
    return tuple(
        atraso if ini + atraso / 1000 >= 0 else 0
        for (ini, _), atraso in zip(segmentos, atrasos, strict=True)
    )


def obter_recortes_das_camadas(corte: Corte, projeto: Projeto) -> dict[str, dict[str, Any]]:
    """Os retângulos da webcam e da tela no layout deste corte (canvas de 1920x1080)."""
    layout = resolver_layout_em_cascata(
        corte.layout_youtube,
        projeto.layout_youtube_padrao,
        AppSettingsService.get().youtube_layout_padrao_global,
    )
    compartilhada = layout["compartilhada"]
    return {"webcam": compartilhada["crop_facecam"], "tela": compartilhada["crop_tela"]}


def _compor_por_parte(
    automatica: tuple[tuple[PedacoDaCorrecao, ...], ...],
    partes: list[ParteDaSincronia],
    ajuste_inteiro_ms: int,
    caixas: dict[Alvo, Caixa | None],
) -> tuple[tuple[ImagemAdiantada, ...] | None, ...]:
    """O que colar em cada trecho tocado por uma parte ou dividido pela virada do atraso;
    vazio quando todos andam inteiros."""

    def compor(do_trecho: tuple[PedacoDaCorrecao, ...]) -> tuple[ImagemAdiantada, ...] | None:
        inteiro = do_trecho[0].inicio_seg, do_trecho[-1].fim_seg
        if len(do_trecho) == 1 and not recortar_partes(partes, *inteiro):
            return None
        pedacos = [
            p
            for automatico in do_trecho
            for p in planejar_trecho(
                (automatico.inicio_seg, automatico.fim_seg),
                partes,
                atraso_automatico_ms=automatico.atraso_ms,
                ajuste_inteiro_ms=ajuste_inteiro_ms,
            )
        ]
        return tuple(
            ImagemAdiantada(p.inicio_seg, p.fim_seg, p.atraso_ms, caixas[p.alvo])
            for p in _emendar(pedacos)
        )

    compostos = tuple(compor(do_trecho) for do_trecho in automatica)
    return compostos if partes or any(c is not None for c in compostos) else ()


def _emendar(pedacos: list[Pedaco]) -> list[Pedaco]:
    """A parte à mão que atravessa a virada volta a ser uma só: cada pedaço é mais uma
    leitura da fonte no ffmpeg."""
    emendados: list[Pedaco] = []
    for p in pedacos:
        antes = emendados[-1] if emendados else None
        if antes and (antes.fim_seg, antes.atraso_ms, antes.alvo) == (
            p.inicio_seg,
            p.atraso_ms,
            p.alvo,
        ):
            emendados[-1] = replace(antes, fim_seg=p.fim_seg)
        else:
            emendados.append(p)
    return emendados


def registrar_o_bruto(
    corte: Corte,
    bruto: Path,
    segmentos: list[tuple[float, float]],
    remendo: RemendoDaWebcam | None,
) -> None:
    """Grava ao lado do bruto os trechos e a sincronia com que ele saiu (D-1024, RN-64)."""
    aplicado = _descrever_o_aplicado(corte, remendo, segmentos)
    trechos_do_bruto.gravar(bruto, segmentos, int(corte.audio_offset_ms or 0), aplicado)


def _descrever_o_aplicado(
    corte: Corte, remendo: RemendoDaWebcam | None, segmentos: list[tuple[float, float]]
) -> SincroniaAplicada:
    """O que o registro do bruto guarda. Sem remendo, nada foi aplicado: se o corte tem
    partes e a correção falhou, o bruto aparece para refazer."""
    if remendo is None:
        return SincroniaAplicada([], [])
    partes = ler_partes_do_corte(corte)
    automatica = remendo.automatica or tuple(
        (PedacoDaCorrecao(ini, fim, atraso_ms),)
        for (ini, fim), atraso_ms in zip(segmentos, remendo.atrasos_ms, strict=True)
    )
    onde = listar_onde_a_automatica_vale(automatica, partes)
    return SincroniaAplicada(
        [asdict(p) for p in recortar_nos_trechos(partes, segmentos)],
        [[p.inicio_seg, p.fim_seg] for p in onde],
        [p.atraso_ms for p in onde],
    )


def listar_onde_a_automatica_vale(
    automatica: tuple[tuple[PedacoDaCorrecao, ...], ...], partes: list[ParteDaSincronia]
) -> list[PedacoDaCorrecao]:
    """Os pedaços em que a correção automática da webcam entra, fora das partes à mão."""
    desligadas = [replace(p, atraso_ms=0) for p in partes]
    return [
        PedacoDaCorrecao(p.inicio_seg, p.fim_seg, p.atraso_ms)
        for do_trecho in automatica
        for automatico in do_trecho
        for p in planejar_trecho(
            (automatico.inicio_seg, automatico.fim_seg),
            desligadas,
            atraso_automatico_ms=automatico.atraso_ms,
            ajuste_inteiro_ms=0,
        )
    ]


def sincronia_ficou_para_tras(corte: Corte, bruto: Path) -> bool:
    """`True` quando a sincronia do corte mudou depois do bruto: a do corte inteiro ou a
    das partes que o bruto mostra. Parte fora dos trechos dele não muda vídeo nenhum."""
    trechos = trechos_do_bruto.ler_trechos(bruto)
    if trechos is None:
        return False
    ajuste_do_bruto = trechos_do_bruto.ler_audio_offset_ms(bruto)
    ajuste_de_hoje = int(getattr(corte, "audio_offset_ms", 0) or 0)
    if ajuste_do_bruto is not None and ajuste_do_bruto != ajuste_de_hoje:
        return True
    aplicada = trechos_do_bruto.ler_sincronia(bruto)
    de_hoje = [asdict(p) for p in recortar_nos_trechos(ler_partes_do_corte(corte), trechos)]
    if aplicada is None:
        return bool(de_hoje)
    if not ajuste_de_hoje:
        de_hoje = [p for p in de_hoje if p in aplicada.partes or not _ja_esta_assim(p, aplicada)]
    return de_hoje != aplicada.partes


def _ja_esta_assim(parte: dict[str, Any], aplicada: SincroniaAplicada) -> bool:
    """A parte "como está na live" onde o bruto não corrigiu nada: refazê-lo daria o mesmo.

    É o que o operador grava ao dispensar o aviso da webcam atrasada (RN-64). Só vale sem
    ajuste do corte inteiro: com ele, a parte zerada move a imagem.
    """
    return parte["atraso_ms"] == 0 and not any(
        de < parte["fim_seg"] and ate > parte["inicio_seg"] for de, ate in aplicada.webcam
    )
