"""RN-74: no `video.mp4` que sobe, a fala do capítulo ainda toca no segundo escrito.

Cada trecho fecha num quadro inteiro, então o arquivo dura uns 24 ms a mais por emenda do que
a conta. Com 24 emendas a fala já atrasa meio segundo; a medida do arquivo é o que corrige.
"""

import asyncio
import json
import shutil
import subprocess
from dataclasses import asdict

import pytest
from app.domain.corte.capitulos import (
    capitulos_da_descricao,
    capitulos_mostrados,
    tempo_do_capitulo,
)
from app.domain.corte.capitulos_por_ponto import Marca, prender_as_marcas
from app.infrastructure.ffmpeg_runner import probe_duracao
from app.infrastructure.render.ffmpeg_commands import build_compose_and_encode_cmd
from app.infrastructure.render.video_encoder import VideoEncoder
from app.models import Corte, MetadadoCorte
from app.services import capitulos_do_final

from tests.infrastructure.test_capitulo_na_fala_do_bruto_rn74 import (
    ASSUNTOS,
    CORTE,
    _conferir,
    live,
)
from tests.infrastructure.test_sincronia_por_parte_no_bruto_rn64 import _gerar

__all__ = ["live"]

pytestmark = [
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg não está no PATH"),
    pytest.mark.integration,
]

# Vinte e quatro emendas em segundos quebrados, longe do começo dos assuntos: 0,37 s a menos
# em cada uma, para o erro de quadro de cada emenda aparecer se ele se somasse.
_BURACOS = [
    (inicio + 2.013 + k * 2.111, inicio + 2.383 + k * 2.111)
    for inicio, _hz in ASSUNTOS.values()
    for k in range(6)
]


def _trechos() -> list[tuple[float, float]]:
    bordas = [CORTE[0], *(b for buraco in _BURACOS for b in buraco), CORTE[1]]
    return list(zip(bordas[::2], bordas[1::2], strict=True))


def _como_no_player(video, destino):
    """O áudio no relógio do arquivo: o vão entre dois trechos não tem amostras, e vira silêncio."""
    relogio = "aresample=async=1:min_hard_comp=0.001:first_pts=0"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-vn", "-af", relogio]
        + [str(destino)],
        check=True,
        capture_output=True,
        timeout=120,
    )
    return destino


def test_a_fala_toca_no_segundo_escrito_no_video_que_sobe(live, tmp_path, monkeypatch):  # noqa: F811
    marcas = [Marca(inicio - CORTE[0], titulo) for titulo, (inicio, _hz) in ASSUNTOS.items()]
    trechos = _trechos()
    presos = prender_as_marcas(marcas, [CORTE])
    linhas = capitulos_mostrados(presos, trechos)

    bruto = _gerar(live, tmp_path / "bruto", trechos)
    final = tmp_path / "video.mp4"
    comando = build_compose_and_encode_cmd(bruto, [], [], final, encoder=VideoEncoder.LIBX264)
    subprocess.run(comando, check=True, capture_output=True, timeout=300)

    descricao = "\n".join(f"{tempo_do_capitulo(c.inicio_seg)} {c.titulo}" for c in linhas)
    registro = {"trechos": trechos, "presos": [asdict(preso) for preso in presos]}
    meta = MetadadoCorte(descricao_youtube=descricao, capitulos_na_live=json.dumps(registro))
    monkeypatch.setattr(capitulos_do_final, "trechos_do_final", lambda _corte: trechos)
    medida = asyncio.run(probe_duracao(final))
    subiu = capitulos_do_final.descricao_do_final(meta, Corte(), medida)

    assert not subiu.sobe_sem_eles and subiu.problemas_dos_capitulos() == []
    assert [c.titulo for c in capitulos_da_descricao(subiu.texto)] == list(ASSUNTOS)
    # Sem contar as emendas, o terceiro abriria 1,08 s antes da fala.
    _conferir(_como_no_player(final, tmp_path / "final.wav"), capitulos_da_descricao(subiu.texto))
