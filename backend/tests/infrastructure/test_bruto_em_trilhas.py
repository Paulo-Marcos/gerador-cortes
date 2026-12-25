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
    """O texto de antes das trilhas, escrito por extenso: é a volta atrás prometida."""
    video, saida, lista = Path("/d/v.mkv"), Path("/w/clip.mkv"), Path("/w/concat_list.txt")
    tmp = Path("/w/tmp").resolve()
    confere = "if %errorlevel% neq 0 exit /b %errorlevel%"

    def corte(inicio: str, duracao: str, part: str) -> str:
        return (
            f'ffmpeg -y -nostdin -fflags +genpts -ss {inicio} -i "{video}" -t {duracao} '
            "-c:v libx264 -preset ultrafast -fps_mode cfr -c:a pcm_s16le "
            f'-avoid_negative_ts make_zero "{tmp / part}"'
        )

    pipeline = _montar(1, [(0.0, 9.0), (10.0, 11.0)])

    assert _por_nome(pipeline).keys() == {"concat_list.txt", "job_bruto.bat"}
    assert _por_nome(pipeline)["job_bruto.bat"].splitlines() == [
        "@echo off",
        "chcp 65001 >nul",
        "setlocal",
        corte("00:00:00.000", "00:00:09.000", "part_000.mkv"),
        confere,
        corte("00:00:10.000", "00:00:01.000", "part_001.mkv"),
        confere,
        "ffmpeg -hide_banner -f concat -safe 0 -protocol_whitelist file,pipe,fd "
        f'-i "{lista}" -map 0:0 -c:0 copy -disposition:0 default '
        "-map 0:1 -c:1 copy -disposition:1 default -movflags +faststart "
        "-default_mode infer_no_subs -ignore_unknown -f matroska -y "
        f'"{tmp / "bruto_montado.mkv"}" && move /y "{tmp / "bruto_montado.mkv"}" "{saida}" >nul',
        "exit /b %errorlevel%",
    ]


def test_cada_corte_da_trilha_para_se_outra_falhou_e_so_mostra_erro():
    falhou = Path("/w/tmp").resolve() / "trilha.falhou"
    linhas = _por_nome(_montar(2))["job_bruto_trilha_1.bat"].splitlines()
    cortes = [i for i, linha in enumerate(linhas) if linha.startswith("ffmpeg")]

    assert len(cortes) == 4
    for i in cortes:
        assert linhas[i - 1] == f'if exist "{falhou}" exit /b 1'
        assert linhas[i].startswith("ffmpeg -v error -stats ")
        assert linhas[i + 1] == f'if %errorlevel% neq 0 (type nul > "{falhou}" & exit /b 1)'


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
