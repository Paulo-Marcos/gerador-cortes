"""O WAV que o ASR ouve tem o mesmo relógio do vídeo, mesmo com emendas no bruto.

O áudio do bruto tem um buraco curto de carimbo em cada emenda. O WAV não guarda
carimbo: sem preencher os buracos, tudo que vem depois adianta, e o tempo de cada
palavra sai adiantado na legenda do short.
"""

import shutil
import subprocess
import wave
from array import array

import pytest
from app.infrastructure import asr_local

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg"),
]

TAXA = 48000
BIPE_SEG = 9.0


def _instante_do_bipe(wav) -> float:
    with wave.open(str(wav), "rb") as arquivo:
        amostras = array("h", arquivo.readframes(arquivo.getnframes()))
        return next(i for i, a in enumerate(amostras) if abs(a) > 8000) / arquivo.getframerate()


@pytest.mark.asyncio
async def test_a_palavra_depois_de_oito_emendas_continua_no_seu_instante(tmp_path):
    bruto = tmp_path / "bruto.mkv"
    # Oito buracos de 20 ms, um por segundo: 160 ms de áudio que só o carimbo conta.
    # Um bloco de 960 amostras a 48 kHz dura exatos 20 ms.
    buracos = "+".join(f"between(t,{s}.0,{s}.015)" for s in range(1, 9))
    subprocess.run(
        [
            *("ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "lavfi", "-i"),
            f"aevalsrc='if(gte(t,{BIPE_SEG}),0.8*sin(2*PI*1000*t),0)':s={TAXA}:n=960:d=10",
            *("-af", f"aselect='not({buracos})'", "-c:a", "pcm_s16le", str(bruto)),
        ],
        check=True,
        timeout=60,
    )

    wav = await asr_local._extrair_audio(bruto, "asr_audio.wav")

    assert _instante_do_bipe(wav) == pytest.approx(BIPE_SEG, abs=0.03)
