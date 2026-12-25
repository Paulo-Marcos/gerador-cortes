"""O bruto interrompido se refaz na mesma pasta: as marcas da vez anterior não valem.

O worker que reinicia refaz o job na mesma `tmp_rerender_*`. A `trilha.falhou` que sobrou
parava todas as trilhas na largada; uma `trilha_N.pronta` velha faria pior, e deixaria o
concat juntar partes de uma trilha que falhou.
"""

import shutil
import sys
from pathlib import Path

import pytest
from app.infrastructure.render.bruto_pipeline import BrutoPipeline, build_bruto_pipeline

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


def _bruto_que_ja_rodou(pasta: Path, video: Path) -> BrutoPipeline:
    """A pasta como fica depois de uma rodada: partes inteiras e as marcas `.pronta`.

    A live some em seguida, para toda trilha da volta falhar sem tocar nas partes velhas.
    """
    live = pasta / "live.mkv"
    pasta.mkdir()
    shutil.copy(video, live)
    pipeline = _montar(pasta, live, 2)
    primeira = _iniciar(pipeline)
    _, erro = primeira.communicate(timeout=60)
    assert primeira.returncode == 0, erro.decode(errors="replace")
    assert len(list(pipeline.tmp_dir.glob("trilha_*.pronta"))) == 2
    (pasta / "clip_raw_1.mkv").unlink()
    live.unlink()
    return pipeline


class TestNoWindows:
    pytestmark = no_windows

    def test_o_bruto_interrompido_se_refaz_na_mesma_pasta(self, tmp_path, fonte):  # noqa: F811
        pipeline = _montar(tmp_path / "Live & ação (1)", fonte, 2)
        for marca in ("trilha.falhou", "trilha_0.pronta", "trilha_1.pronta"):
            (pipeline.tmp_dir / marca).touch()

        processo = _iniciar(pipeline)
        _, erro = processo.communicate(timeout=60)

        assert processo.returncode == 0, erro.decode(errors="replace")
        assert (pipeline.tmp_dir.parent / "clip_raw_1.mkv").stat().st_size > 1024

    def test_marca_velha_de_pronta_nao_esconde_a_falha_da_volta(self, tmp_path, fonte):  # noqa: F811
        pipeline = _bruto_que_ja_rodou(tmp_path / "corte", fonte)

        volta = _iniciar(pipeline)
        volta.communicate(timeout=60)

        assert volta.returncode != 0
        assert not (tmp_path / "corte" / "clip_raw_1.mkv").exists()

    def test_sem_a_limpeza_o_mesmo_cenario_entregaria_as_partes_velhas(self, tmp_path, fonte):  # noqa: F811
        """O controle: prova que o teste acima falha sem a correção."""
        pipeline = _bruto_que_ja_rodou(tmp_path / "corte", fonte)
        bat = tmp_path / "corte" / "job_bruto.bat"
        antes, limpeza, depois = bat.read_text(encoding="utf-8").partition("2>nul & ")
        assert limpeza
        bat.write_text(antes[: antes.rindex("del /q")] + depois, encoding="utf-8")

        volta = _iniciar(pipeline)
        volta.communicate(timeout=60)

        assert volta.returncode == 0
        assert (tmp_path / "corte" / "clip_raw_1.mkv").exists()
