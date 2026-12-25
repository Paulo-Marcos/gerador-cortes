"""O bruto interrompido se refaz na mesma pasta: as marcas da vez anterior não valem.

O worker que reinicia refaz o job na mesma `tmp_rerender_*`. A `trilha.falhou` que sobrou
parava todas as trilhas na largada; uma `trilha_N.pronta` velha faria pior, e deixaria o
concat juntar partes de uma trilha que falhou.
"""

import shutil
import sys
from pathlib import Path

import pytest
from app.infrastructure.render.bruto_pipeline import build_bruto_pipeline

from tests.infrastructure.test_bruto_em_trilhas_no_windows import _iniciar, _montar, fonte

__all__ = ["fonte"]

no_windows = [
    pytest.mark.skipif(sys.platform != "win32", reason="o bruto roda num .bat"),
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg não está no PATH"),
    pytest.mark.integration,
]


def test_o_job_apaga_as_marcas_antes_de_soltar_as_trilhas():
    pipeline = build_bruto_pipeline(
        Path("/d/v.mkv"), Path("/w/c.mkv"), Path("/w"), Path("/w/tmp"), [(0, 1), (2, 3)], trilhas=2
    )
    bat = pipeline.files[Path("/w/job_bruto.bat")]
    marcas = Path("/w/tmp").resolve() / "trilha*"

    assert f'del /q "{marcas}" 2>nul & .\\job_bruto_trilha_0.bat | ' in bat


@pytest.fixture
def interrompido(tmp_path, fonte):  # noqa: F811 — a fixture importada
    """Um bruto que parou no meio: ficaram as marcas de falha e de trilha pronta."""
    pipeline = _montar(tmp_path / "Live & ação (1)", fonte, 2)
    for marca in ("trilha.falhou", "trilha_0.pronta", "trilha_1.pronta"):
        (pipeline.tmp_dir / marca).touch()
    return pipeline


@pytest.mark.usefixtures("interrompido")
class TestNoWindows:
    pytestmark = no_windows

    def test_o_bruto_interrompido_se_refaz_na_mesma_pasta(self, interrompido):
        processo = _iniciar(interrompido)
        _, erro = processo.communicate(timeout=60)

        assert processo.returncode == 0, erro.decode(errors="replace")
        assert (interrompido.tmp_dir.parent / "clip_raw_1.mkv").stat().st_size > 1024

    def test_marca_velha_de_pronta_nao_esconde_a_falha_da_volta(self, interrompido):
        (interrompido.tmp_dir / "part_000.mkv").mkdir()  # o ffmpeg não abre a saída

        processo = _iniciar(interrompido)
        processo.communicate(timeout=60)

        assert processo.returncode != 0
        assert not (interrompido.tmp_dir.parent / "clip_raw_1.mkv").exists()
