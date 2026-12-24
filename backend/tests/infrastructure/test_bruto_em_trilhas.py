"""Os trechos do bruto cortados ao mesmo tempo: os comandos e o `.bat`."""

from pathlib import Path

import pytest
from app.infrastructure.render.bruto_pipeline import BrutoPipeline, build_bruto_pipeline

TRECHOS = [(0.0, 9.0), (10.0, 11.0), (20.0, 22.0), (30.0, 33.0), (40.0, 41.0)]


def _montar(trilhas: int | None, trechos=TRECHOS) -> BrutoPipeline:
    extra = {} if trilhas is None else {"trilhas": trilhas}
    return build_bruto_pipeline(
        Path("/d/v.mkv"), Path("/w/clip.mkv"), Path("/w"), Path("/w/tmp"), trechos, **extra
    )


def _por_nome(pipeline: BrutoPipeline) -> dict[str, str]:
    return {Path(caminho).name: texto for caminho, texto in pipeline.files.items()}


def _cortes(texto: str) -> list[str]:
    return [
        linha.replace("-v error -stats ", "")
        for linha in texto.splitlines()
        if linha.startswith("ffmpeg") and "-f concat" not in linha
    ]


def test_uma_trilha_e_o_bat_de_sempre():
    assert _montar(1) == _montar(None)


def test_um_trecho_so_nao_abre_trilha():
    assert _montar(3, [(0.0, 5.0)]) == _montar(None, [(0.0, 5.0)])


@pytest.mark.parametrize("trilhas", [2, 3])
def test_as_trilhas_cortam_os_mesmos_trechos_com_os_mesmos_comandos(trilhas):
    serie, paralelo = _por_nome(_montar(None)), _por_nome(_montar(trilhas))
    das_trilhas = [
        corte
        for nome, texto in paralelo.items()
        if nome.startswith("job_bruto_trilha_")
        for corte in _cortes(texto)
    ]

    assert sorted(das_trilhas) == sorted(_cortes(serie["job_bruto.bat"]))
    assert paralelo["concat_list.txt"] == serie["concat_list.txt"]


def test_o_trecho_longo_fica_sozinho_e_os_curtos_na_outra_trilha():
    arquivos = _por_nome(_montar(2))

    assert len(_cortes(arquivos["job_bruto_trilha_0.bat"])) == 1
    assert "part_000.mkv" in arquivos["job_bruto_trilha_0.bat"]
    assert len(_cortes(arquivos["job_bruto_trilha_1.bat"])) == 4


def test_o_concat_so_vem_depois_de_conferir_cada_trilha():
    linhas = _por_nome(_montar(3))["job_bruto.bat"].splitlines()

    assert linhas[3].count(" | ") == 2
    assert [linha.startswith("if not exist") for linha in linhas[4:7]] == [True] * 3
    assert "-f concat" in linhas[7]
    assert linhas[-1] == "exit /b %errorlevel%"
