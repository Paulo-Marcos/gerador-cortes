"""D-1159: o ffmpeg que monta o sprite da filmstrip.

O custo numa live longa é o risco desta extração: decodificar 40 minutos de 1080p
quadro a quadro para guardar 240 miniaturas. O comando lê só os quadros-chave e
salta direto para a janela; o teste fixa as duas coisas e prova, com um vídeo de
verdade, que o sprite sai com os quadros lado a lado.
"""

import shutil
import subprocess

import pytest
from app.infrastructure import quadros_da_faixa
from app.infrastructure.quadros_da_faixa import extrair_faixa_de_quadros, montar_comando_da_faixa

_FFMPEG = shutil.which("ffmpeg")
precisa_de_ffmpeg = pytest.mark.skipif(_FFMPEG is None, reason="ffmpeg nao esta no PATH")


def _comando(**kwargs):
    padrao = {
        "video": "live.mkv",
        "inicio_seg": 600.0,
        "duracao_seg": 120.0,
        "quantidade": 60,
        "largura": 160,
        "altura": 90,
        "destino": "sprite.jpg",
    }
    return montar_comando_da_faixa(**{**padrao, **kwargs})


def test_le_so_os_quadros_chave():
    cmd = _comando()

    assert cmd[cmd.index("-skip_frame") + 1] == "nokey"
    assert cmd.index("-skip_frame") < cmd.index("-i")


def test_salta_para_a_janela_antes_de_abrir_o_video():
    # `-ss` e `-t` antes do `-i`: o ffmpeg busca pelo índice em vez de decodificar
    # a live desde o segundo zero.
    cmd = _comando()
    entrada = cmd.index("-i")

    assert cmd[cmd.index("-ss") + 1] == "600.0" and cmd.index("-ss") < entrada
    assert cmd[cmd.index("-t") + 1] == "120.0" and cmd.index("-t") < entrada


def test_monta_uma_imagem_so_com_os_quadros_em_fila():
    cmd = _comando()
    filtro = cmd[cmd.index("-vf") + 1]

    assert "fps=fps=60/120.0" in filtro
    assert "scale=160:90" in filtro
    assert filtro.endswith("tile=60x1")
    assert cmd[cmd.index("-frames:v") + 1] == "1"
    assert cmd[-1] == "sprite.jpg"


def test_sem_audio_nem_legenda():
    cmd = _comando()

    assert {"-an", "-sn", "-dn"} <= set(cmd)


@pytest.mark.asyncio
async def test_extracao_tem_limite_de_tempo_e_avisa_quando_falha(monkeypatch, tmp_path):
    pedidos = []

    class Resultado:
        returncode = 1
        stderr_tail = "moov atom not found"

    async def ffmpeg_falso(cmd, *, label, timeout):
        pedidos.append(timeout)
        return Resultado()

    monkeypatch.setattr(quadros_da_faixa, "run_ffmpeg", ffmpeg_falso)

    with pytest.raises(RuntimeError, match="moov atom"):
        await extrair_faixa_de_quadros(
            "x.mkv", 0.0, 10.0, quantidade=5, largura=160, altura=90, destino=tmp_path / "s.jpg"
        )
    assert pedidos == [quadros_da_faixa.TIMEOUT_DA_FAIXA_SEG]
    assert not list(tmp_path.iterdir()), "a falha não deixa sprite pela metade"


@precisa_de_ffmpeg
@pytest.mark.asyncio
async def test_o_sprite_sai_com_um_quadro_ao_lado_do_outro(tmp_path):
    video = tmp_path / "live.mkv"
    subprocess.run(
        [
            _FFMPEG,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=640x360:rate=10:duration=30",
            "-c:v",
            "libx264",
            "-g",
            "20",
            "-pix_fmt",
            "yuv420p",
            str(video),
        ],
        check=True,
        timeout=60,
    )
    destino = tmp_path / "sprite.jpg"

    await extrair_faixa_de_quadros(
        str(video), 4.0, 20.0, quantidade=10, largura=160, altura=90, destino=destino
    )

    sonda = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0",
            str(destino),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    assert sonda.stdout.strip() == "1600,90"
    assert [p.name for p in tmp_path.iterdir() if p.name != "live.mkv"] == ["sprite.jpg"]
