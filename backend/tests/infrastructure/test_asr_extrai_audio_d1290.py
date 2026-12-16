"""D-1290: a extração do áudio para a transcrição no computador chama o ffmpeg (RN-49).

Em 15/12/2026, na PROD, a transcrição no computador parou em `[WinError 2]`: o comando
saía como `-y -i video.mkv ...`, sem o `ffmpeg` na frente, e o Windows procurava um
programa chamado `-y`. Os testes da D-1286 trocam `_extrair_audio` por um dublê, então
nenhum deles executava esse comando.
"""

import shutil
import subprocess
import wave

import pytest
from app.infrastructure import asr_local


@pytest.mark.asyncio
async def test_o_comando_comeca_pelo_programa(monkeypatch, tmp_path):
    comandos: list[list[str]] = []

    async def run_ffmpeg_simple(cmd, **_opcoes):
        comandos.append(cmd)

    monkeypatch.setattr(asr_local, "run_ffmpeg_simple", run_ffmpeg_simple)

    wav = await asr_local._extrair_audio(tmp_path / "video.mkv", "asr_live.wav")

    assert wav == tmp_path / "asr_live.wav"
    assert comandos[0][0] == "ffmpeg"


@pytest.mark.integration
@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg")
@pytest.mark.asyncio
async def test_extrai_do_video_um_wav_mono_de_16_khz(tmp_path):
    video = tmp_path / "video.mkv"
    origem = ["-f", "lavfi", "-i", "sine=frequency=440:duration=2:sample_rate=48000"]
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", *origem, "-ac", "2", "-c:a", "aac", str(video)],
        check=True,
        timeout=60,
    )

    wav = await asr_local._extrair_audio(video, "asr_live.wav")

    with wave.open(str(wav), "rb") as arquivo:
        assert (arquivo.getnchannels(), arquivo.getframerate()) == (1, 16000)
        assert arquivo.getnframes() / arquivo.getframerate() == pytest.approx(2.0, abs=0.1)
