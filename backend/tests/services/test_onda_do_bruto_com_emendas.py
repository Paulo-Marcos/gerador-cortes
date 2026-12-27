"""A onda do bruto no tempo do arquivo, mesmo com muitas emendas.

O bruto daqui sai dos comandos de verdade do `bruto_pipeline`. Cada trecho termina no meio de
um quadro: a imagem fecha no quadro seguinte, a voz não, e sobra um buraco de tempo no áudio.
"""

import shutil
import subprocess
from pathlib import Path

import pytest
from app.infrastructure.render.bruto_pipeline import _concat_cmd_losslesscut_style, _per_segment_cmd
from app.services import waveform_bruto
from app.services.media_proxy import MediaProxyService

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg nao esta no PATH")

QUADRO = 1 / 30
TRECHOS_CURTOS = 40
# 11 quadros e um tiquinho: a imagem fecha em 12, e cada emenda deixa ~30 ms de buraco.
TRECHO = 11 * QUADRO + 0.003
SILENCIO_FINAL = 20.0


def _rodar(comando: str) -> None:
    subprocess.run(comando, shell=True, check=True, capture_output=True, timeout=120)


@pytest.fixture(scope="module")
def bruto(tmp_path_factory) -> Path:
    """40 trechos curtos e mudos; depois um longo, com um bipe a 1 s do começo dele."""
    pasta = tmp_path_factory.mktemp("bruto")
    live = pasta / "live.mkv"
    _rodar(
        "ffmpeg -y -v error -f lavfi -i color=c=black:s=64x36:r=30:d=40 -f lavfi -i "
        "\"aevalsrc='if(between(t,11,11.1),0.8*sin(2*PI*1000*t),0)':s=48000:d=40\" "
        f'-c:v libx264 -preset ultrafast -c:a pcm_s16le "{live}"'
    )
    curto = pasta / "curto.mkv"
    _rodar(_per_segment_cmd(live, 1.0, 1.0 + TRECHO, curto))
    longo = pasta / "longo.mkv"
    _rodar(_per_segment_cmd(live, 10.0, 10.0 + SILENCIO_FINAL, longo))
    lista = pasta / "lista.txt"
    partes = [curto] * TRECHOS_CURTOS + [longo]
    lista.write_text("\n".join(f"file '{p.as_posix()}'" for p in partes), encoding="utf-8")
    saida = pasta / "clip_raw_1.mkv"
    _rodar(_concat_cmd_losslesscut_style(lista, saida))
    return saida


def _duracao(arquivo: Path) -> float:
    saida = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", arquivo],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    ).stdout
    return float(saida)


async def _onda(monkeypatch, bruto: Path) -> dict:
    class Corte:
        duracao_clip_seg = _duracao(bruto)

    class Sessao:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def get(self, _modelo, _id):
            return Corte()

    monkeypatch.setattr(waveform_bruto, "AsyncSessionLocal", Sessao)
    monkeypatch.setattr(waveform_bruto, "_bruto_em_disco", lambda _corte: bruto)
    return await waveform_bruto.picos_do_bruto("c1", force=True)


@pytest.mark.asyncio
async def test_o_bipe_e_desenhado_no_instante_em_que_toca(monkeypatch, bruto):
    dados = await _onda(monkeypatch, bruto)
    picos = dados["peaks"]
    desenhado = next(i for i, p in enumerate(picos) if abs(p) > 0.5) / len(picos)
    desenhado *= dados["duration_sec"]

    inicio_do_longo = _duracao(bruto) - SILENCIO_FINAL
    assert desenhado == pytest.approx(inicio_do_longo + 1.0, abs=0.09)


@pytest.mark.asyncio
async def test_a_onda_dura_o_mesmo_que_o_arquivo(monkeypatch, bruto):
    dados = await _onda(monkeypatch, bruto)
    assert dados["duration_sec"] == pytest.approx(_duracao(bruto), abs=0.01)


@pytest.mark.asyncio
async def test_o_silencio_depois_da_voz_tambem_conta(monkeypatch, tmp_path):
    """A imagem passa da voz: a onda para no fim do arquivo, e não se estica para cobri-lo."""
    arquivo = tmp_path / "clip_raw_1.mkv"
    _rodar(
        "ffmpeg -y -v error -f lavfi -i color=c=black:s=64x36:r=30:d=12 "
        f'-f lavfi -i sine=frequency=440:duration=9 -c:v libx264 -c:a pcm_s16le "{arquivo}"'
    )
    dados = await _onda(monkeypatch, arquivo)
    picos = [abs(p) for p in dados["peaks"]]
    assert dados["duration_sec"] == pytest.approx(12, abs=0.05)
    assert max(picos[int(len(picos) * 0.77) :]) == 0


@pytest.mark.asyncio
async def test_sem_a_duracao_do_arquivo_a_onda_sai_mas_nao_fica_em_disco(monkeypatch, tmp_path):
    """Uma falha passageira do ffprobe não pode virar a onda definitiva do bruto."""
    arquivo = tmp_path / "clip_raw_1.mkv"
    _rodar(f'ffmpeg -y -v error -f lavfi -i sine=duration=3 -c:a pcm_s16le "{arquivo}"')

    async def sem_resposta(_caminho):
        return None

    with monkeypatch.context() as falha:
        falha.setattr(waveform_bruto, "probe_duracao", sem_resposta)
        assert (await _onda(falha, arquivo))["peaks"]
    assert not list(tmp_path.glob("waveform_bruto_*"))

    await _onda(monkeypatch, arquivo)
    assert len(list(tmp_path.glob("waveform_bruto_*.json"))) == 1


def test_a_onda_antiga_em_disco_nao_e_reaproveitada(tmp_path):
    """O cache da conta velha tem a onda sem os buracos: o nome precisa mudar."""
    import hashlib

    bruto = tmp_path / "clip_raw_1.mkv"
    bruto.write_bytes(b"x" * 10)
    st = bruto.stat()
    velho = hashlib.md5(f"{st.st_size}_{int(st.st_mtime)}_1200_v1".encode()).hexdigest()[:10]
    assert velho not in waveform_bruto.caminho_do_cache(bruto, 1200).name


def test_o_proxy_do_editor_segue_sem_filtro(monkeypatch):
    """O proxy é FLAC contínuo: a leitura dele não muda."""
    comandos = []

    def falso(cmd, **_):
        comandos.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr("app.services.media_proxy.subprocess.run", falso)
    MediaProxyService._decode_proxy_to_f32("proxy.flac")
    assert "-af" not in comandos[0]
