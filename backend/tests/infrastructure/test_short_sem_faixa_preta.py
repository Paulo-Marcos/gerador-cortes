"""O short sai sem faixa preta em cima e embaixo (issue #564).

Os filtros de cinema trazem o letterbox 2.35:1 do vídeo longo: duas barras
pretas de 8% da altura. No short elas caíam no topo e no rodapé do quadro 9:16
já montado, por cima do vídeo e do eco; o PNG do palco só as cobria onde não
havia janela encostada na borda.

O bruto dos testes de imagem é todo branco: preto no arquivo é obra do comando.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from app.domain.short.arranjo_short import Arranjo, Disposicao, ModoPalco, montar_modelo
from app.domain.short.formato_video import HORIZONTAL
from app.domain.short.palco_short import PlanoPalco, montar_plano
from app.infrastructure.render.cinema_filters import (
    FILTROS_CINEMA,
    LETTERBOX_235,
    get_filtro_vf,
    montar_grade_sem_letterbox,
)
from app.infrastructure.render.ffmpeg_short import (
    FUNDO_ECO,
    build_palco_vertical_cmd,
    build_recorte_vertical_cmd,
)
from PIL import Image, ImageDraw

REGIOES = {
    "pessoa": {"x": 24, "y": 410, "w": 340, "h": 260},
    "tela": {"x": 365, "y": 180, "w": 1325, "h": 720},
}
ARRANJOS = {
    "cheia": Arranjo(),
    "empilhada": Arranjo(modo=ModoPalco.DIVIDIDA),
    "insert": Arranjo(modo=ModoPalco.DIVIDIDA, disposicao=Disposicao.INSERT),
}
COR_DO_PALCO = (200, 60, 60)
# Luma abaixo disto é preto aos olhos; o eco de um bruto branco fica perto de 89.
LUMA_DO_PRETO = 40

exige_ffmpeg = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="exige ffmpeg no PATH"),
]


def _plano(arranjo: str) -> PlanoPalco:
    return montar_plano(montar_modelo(ARRANJOS[arranjo], REGIOES), REGIOES)


def _cmd_do_palco(entrada: Path, saida: Path, arranjo: str, filtro: str, **opcoes) -> list[str]:
    return build_palco_vertical_cmd(
        entrada,
        saida,
        inicio_seg=0.0,
        duracao_seg=0.2,
        plano=_plano(arranjo),
        filtro=filtro,
        **opcoes,
    )


def _cmd_sem_regiao(entrada: Path, saida: Path, filtro: str) -> list[str]:
    return build_recorte_vertical_cmd(
        entrada, saida, inicio_seg=0.0, duracao_seg=0.2, filtro=filtro, origem=HORIZONTAL
    )


class TestComando:
    """Sem ffmpeg: o que cada filtro da tela de Ajustes põe no comando do short."""

    @pytest.mark.parametrize("filtro", FILTROS_CINEMA)
    @pytest.mark.parametrize("arranjo", ARRANJOS)
    def test_o_palco_nao_desenha_barra_preta(self, filtro, arranjo):
        cmd = _cmd_do_palco(Path("b.mkv"), Path("o.mp4"), arranjo, filtro)

        assert "color=black" not in cmd[cmd.index("-filter_complex") + 1]

    @pytest.mark.parametrize("filtro", FILTROS_CINEMA)
    def test_o_corte_sem_regiao_nao_desenha_barra_preta(self, filtro):
        cmd = _cmd_sem_regiao(Path("b.mkv"), Path("o.mp4"), filtro)

        assert "color=black" not in cmd[cmd.index("-vf") + 1]

    @pytest.mark.parametrize("filtro", FILTROS_CINEMA)
    def test_a_cor_do_filtro_continua_inteira(self, filtro):
        """Só o letterbox sai: a grade de cor é a mesma do vídeo longo."""
        grade = montar_grade_sem_letterbox(filtro)

        assert ",".join([grade, *LETTERBOX_235]) == get_filtro_vf(filtro)
        cmd = _cmd_do_palco(Path("b.mkv"), Path("o.mp4"), "cheia", filtro)
        assert grade in cmd[cmd.index("-filter_complex") + 1]

    def test_filtro_desconhecido_nao_tem_grade(self):
        assert montar_grade_sem_letterbox("nenhum") is None


class TestImagem:
    """Com ffmpeg: o que se vê no topo e no rodapé do arquivo."""

    pytestmark = exige_ffmpeg

    @pytest.fixture(scope="class")
    def bruto_branco(self, tmp_path_factory) -> Path:
        caminho = tmp_path_factory.mktemp("bruto") / "branco.mp4"
        _rodar(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=white:s=1920x1080:r=30:d=0.3", caminho])
        return caminho

    @pytest.mark.parametrize("fundo", ["palco", "eco"])
    @pytest.mark.parametrize("arranjo", ARRANJOS)
    def test_nenhuma_borda_do_quadro_sai_preta(self, bruto_branco, tmp_path, arranjo, fundo):
        opcoes = (
            {"fundo_cor": FUNDO_ECO}
            if fundo == "eco"
            else {"palco_png": _palco_em_png(_plano(arranjo), tmp_path)}
        )
        saida = tmp_path / "short.mp4"
        _rodar(_cmd_do_palco(bruto_branco, saida, arranjo, "bypass_dourado_aberto", **opcoes))

        assert _linhas_pretas(_primeiro_quadro(saida)) == []

    def test_o_corte_sem_regiao_enche_o_quadro(self, bruto_branco, tmp_path):
        saida = tmp_path / "short.mp4"
        _rodar(_cmd_sem_regiao(bruto_branco, saida, "bypass_dourado_aberto"))

        assert _linhas_pretas(_primeiro_quadro(saida)) == []

    def test_onde_o_video_nao_cobre_aparece_o_palco(self, bruto_branco, tmp_path):
        """Na empilhada, a área acima da tela é do palco, na cor dele."""
        palco = _palco_em_png(_plano("empilhada"), tmp_path)
        saida = tmp_path / "short.mp4"
        _rodar(
            _cmd_do_palco(
                bruto_branco, saida, "empilhada", "bypass_dourado_aberto", palco_png=palco
            )
        )

        topo = _primeiro_quadro(saida).getpixel((540, 80))
        # O encode em yuv420p desloca a cor alguns níveis.
        assert all(abs(obtido - cor) <= 12 for obtido, cor in zip(topo, COR_DO_PALCO, strict=True))


def _rodar(cmd: list) -> None:
    resultado = subprocess.run([str(c) for c in cmd], capture_output=True, timeout=120, check=False)
    assert resultado.returncode == 0, resultado.stderr.decode(errors="replace")[-1500:]


def _palco_em_png(plano: PlanoPalco, pasta: Path) -> Path:
    """Um dublê do PNG do Remotion: chapado, com as janelas do plano transparentes."""
    imagem = Image.new("RGBA", (1080, 1920), (*COR_DO_PALCO, 255))
    pincel = ImageDraw.Draw(imagem)
    for recorte in plano.recortes:
        j = recorte.janela
        pincel.rectangle((j["x"], j["y"], j["x"] + j["w"] - 1, j["y"] + j["h"] - 1), fill=0)
    caminho = pasta / "palco.png"
    imagem.save(caminho)
    return caminho


def _primeiro_quadro(video: Path) -> Image.Image:
    quadro = video.with_suffix(".png")
    _rodar(["ffmpeg", "-y", "-i", video, "-frames:v", "1", quadro])
    return Image.open(quadro).convert("RGB")


def _linhas_pretas(quadro: Image.Image) -> list[int]:
    """As linhas do quadro cujo centro é preto."""
    cinza = quadro.convert("L")
    return [y for y in range(cinza.height) if cinza.getpixel((540, y)) < LUMA_DO_PRETO]
