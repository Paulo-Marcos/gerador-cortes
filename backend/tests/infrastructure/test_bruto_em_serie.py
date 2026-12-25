"""O bruto de um corte sem ajuste por parte: o `.bat` de sempre, letra por letra (RN-64)."""

from pathlib import Path

from app.infrastructure.render.bruto_pipeline import build_bruto_pipeline


def test_sem_parte_ajustada_e_o_bat_de_sempre():
    video, saida, lista = Path("/d/v.mkv"), Path("/w/clip.mkv"), Path("/w/concat_list.txt")
    tmp = Path("/w/tmp").resolve()
    confere = "if %errorlevel% neq 0 exit /b %errorlevel%"

    def corte(inicio: str, duracao: str, part: str) -> str:
        return (
            f'ffmpeg -y -nostdin -fflags +genpts -ss {inicio} -i "{video}" -t {duracao} '
            "-c:v libx264 -preset ultrafast -fps_mode cfr -c:a pcm_s16le "
            f'-avoid_negative_ts make_zero "{tmp / part}"'
        )

    pipeline = build_bruto_pipeline(
        video, saida, Path("/w"), Path("/w/tmp"), [(0.0, 9.0), (10.0, 11.0)]
    )
    arquivos = {Path(caminho).name: texto for caminho, texto in pipeline.files.items()}

    assert arquivos.keys() == {"concat_list.txt", "job_bruto.bat"}
    assert arquivos["job_bruto.bat"].splitlines() == [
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
