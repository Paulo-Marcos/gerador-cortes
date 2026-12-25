"""Acompanhar o rosto no short com palco (RN-62).

Junta o que se vê na câmera (`infrastructure/rosto_na_regiao`) com a conta da janela
(`domain/short/rosto_no_recorte`). É chamado de dentro da resolução do palco, que a
prévia e o render usam, e por isso os dois param a janela no mesmo ponto.

A leitura custa um ou dois segundos e depende só do arquivo, do recorte e dos
instantes. Fica na memória, e não no banco: gravada, ela envelheceria calada quando o
bruto, o recorte ou as bordas mudassem.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from app.core.channel_paths import resolver_do_projeto
from app.domain.short.enquadramento_rosto import decidir_ponto_fixo, momentos_do_trecho
from app.domain.short.palco_short import PlanoPalco
from app.domain.short.rosto_no_recorte import (
    EstadoDoRosto,
    LeituraDaCamera,
    RostoNoPalco,
    achar_camera,
    explicar_impedimento,
    posicionar,
)
from app.infrastructure.detector_rosto import DeteccaoIndisponivel
from app.infrastructure.rosto_na_regiao import ler_regiao
from app.models import Corte, Short

logger = logging.getLogger(__name__)

# Um corte rende uns oito shorts; isto cobre algumas dezenas de cortes abertos.
_MAXIMO_DE_LEITURAS = 256
_leituras: dict[tuple, LeituraDaCamera] = {}
_uma_por_vez = asyncio.Lock()

# Não vai para a memória: a próxima consulta tenta de novo.
_SEM_LEITURA = LeituraDaCamera(None, "não consegui olhar o vídeo para achar o rosto")
_VERDE_INCERTO = (
    "há verde nas bordas da câmera, e não dá para saber se é o fundo atrás da pessoa "
    "ou a faixa da live"
)


async def acompanhar_rosto(
    short: Short, corte: Corte, plano: PlanoPalco
) -> tuple[PlanoPalco, dict[str, str]]:
    """O plano com a janela da câmera no rosto, e o estado para a tela explicar.

    Falha ao olhar o vídeo não sobe: a prévia e o render passam por aqui, e nenhum dos
    dois pode cair por causa do enquadramento. O plano volta como veio, que é o centro
    de sempre.
    """
    impedimento = explicar_impedimento(plano)
    if impedimento:
        return plano, _descrever(RostoNoPalco(EstadoDoRosto.INDISPONIVEL, impedimento))
    if not short.acompanhar_rosto:
        return plano, _descrever(
            RostoNoPalco(EstadoDoRosto.DESLIGADO, "A janela fica no centro da câmera.")
        )
    indice = achar_camera(plano)
    assert indice is not None  # `explicar_impedimento` já recusou o plano sem câmera
    try:
        leitura = await _ler_camera(short, corte, plano.recortes[indice].crop)
    except DeteccaoIndisponivel as exc:
        logger.warning("[Rosto] short=%s sem deteccao: %s", short.id[:8], exc)
        leitura = _SEM_LEITURA
    except Exception:
        # O OpenCV levanta o que quiser, e o bruto pode sumir no meio da leitura.
        logger.exception("[Rosto] short=%s falhou ao olhar o video", short.id[:8])
        leitura = _SEM_LEITURA
    novo, rosto = posicionar(plano, leitura)
    return novo, _descrever(rosto)


async def _ler_camera(short: Short, corte: Corte, regiao: dict) -> LeituraDaCamera:
    bruto = _achar_bruto(corte)
    if bruto is None:
        return LeituraDaCamera(None, "o bruto deste corte não está em disco")
    momentos = momentos_do_trecho(short.segmentos, float(short.inicio_seg), float(short.fim_seg))
    arquivo = bruto.stat()
    recorte = tuple(int(regiao[lado]) for lado in ("x", "y", "w", "h"))
    chave = (str(bruto), arquivo.st_mtime_ns, arquivo.st_size, recorte, tuple(momentos))

    async with _uma_por_vez:
        if chave not in _leituras:
            leitura = await ler_regiao(bruto, regiao, momentos)
            veredito = decidir_ponto_fixo(leitura.quadros)
            camera = LeituraDaCamera(veredito.foco_x, veredito.motivo, leitura.livre)
            if leitura.verde_incerto and veredito.foco_x is not None:
                camera = LeituraDaCamera(None, _VERDE_INCERTO)
            while len(_leituras) >= _MAXIMO_DE_LEITURAS:
                _leituras.pop(next(iter(_leituras)))
            _leituras[chave] = camera
            logger.info(
                "[Rosto] short=%s na camera=%s (%s)",
                short.id[:8],
                camera.centro_x,
                camera.motivo,
            )
        return _leituras[chave]


def _achar_bruto(corte: Corte) -> Path | None:
    if not corte.arquivo_clip_path:
        return None
    caminho = resolver_do_projeto(corte.arquivo_clip_path, corte.projeto_id)
    return caminho if caminho.is_file() else None


def _descrever(rosto: RostoNoPalco) -> dict[str, str]:
    return {"estado": rosto.estado.value, "motivo": rosto.motivo}
