"""RN-69: as passagens de lives diferentes viram um vídeo só, sem deslizar nem estalar.

Com ffmpeg de verdade. Cada fonte pisca um quadro branco e apita junto, uma vez por segundo:
no vídeo montado, a distância entre o clarão e o apito é a sincronia.
"""

from __future__ import annotations

import array
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from app.domain.passagem.video_montado import duracao_no_video
from app.infrastructure import emenda_das_passagens as emenda
from app.infrastructure import video_da_passagem
from app.infrastructure.render.imagem_adiantada import ImagemAdiantada

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg"),
]

TAXA = 48000


def _rodar(cmd: list[str]) -> bytes:
    return subprocess.run(cmd, check=True, capture_output=True, timeout=120).stdout


def _fonte(
    destino: Path,
    *,
    tamanho: str = "320x180",
    fps: str = "30",
    taxa: int = 48000,
    canais: int = 2,
    webcam_atrasada_seg: float = 0.0,
) -> Path:
    """A metade esquerda é a webcam e a direita é a tela; as duas piscam no segundo cheio."""
    largura, altura = map(int, tamanho.split("x"))
    # O milésimo: 2,0 calculado como 1,9999... acenderia um quadro depois.
    pisca = "lt(mod(T-{0}+10.001\\,1)\\,0.04)"
    luma = (
        f"if(lt(X\\,{largura // 2})\\,235*{pisca.format(webcam_atrasada_seg)}"
        f"\\,235*{pisca.format(0)})"
    )
    _rodar(
        [
            *("ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i"),
            f"color=black:s={largura}x{altura}:r={fps}:d=20,format=gray,geq=lum='{luma}'",
            *("-f", "lavfi", "-i"),
            f"aevalsrc='0.5*sin(2*PI*1000*t)*lt(mod(t\\,1)\\,0.04)':s={taxa}:d=20",
            *("-c:v", "libx264", "-preset", "ultrafast", "-g", "50", "-pix_fmt", "yuv420p"),
            *("-c:a", "aac", "-ac", str(canais), str(destino)),
        ]
    )
    return destino


def _clarao(video: Path, metade: str) -> list[float]:
    x = "0" if metade == "webcam" else "iw/2"
    quadros = _rodar(
        [
            *("ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-vf"),
            f"crop=iw/2:ih:{x}:0,scale=1:1:flags=area,format=gray",
            *("-fps_mode", "passthrough", "-f", "rawvideo", "-"),
        ]
    )
    acesos = [i for i, brilho in enumerate(quadros) if brilho > 100]
    return [i / 30 for i in acesos if i - 1 not in acesos]


def _amostras(video: Path) -> array.array:
    # Pelo relógio do arquivo, como o player: o AAC começa 21 ms antes do zero.
    cru = _rodar(
        [
            *("ffmpeg", "-v", "error", "-nostdin", "-copyts", "-i", str(video)),
            *("-ac", "1", "-af", "aresample=async=1:min_hard_comp=0.001:first_pts=0"),
            *("-ar", str(TAXA), "-f", "s16le", "-"),
        ]
    )
    return array.array("h", cru)


def _apitos(video: Path) -> list[float]:
    achados, ultimo = [], -TAXA
    for i, amostra in enumerate(_amostras(video)):
        if abs(amostra) > 3000:
            if i - ultimo > TAXA // 2:
                achados.append(i / TAXA)
            ultimo = i
    return achados


def _formato(video: Path) -> tuple:
    dados = json.loads(
        _rodar(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(video)])
    )
    imagem, som = dados["streams"]
    return (
        *(imagem["width"], imagem["height"], imagem["r_frame_rate"], imagem["pix_fmt"]),
        *(som["sample_rate"], som["channels"]),
    )


def _pedaco(fonte: Path, inicio: float, fim: float, **mais) -> emenda.Pedaco:
    return emenda.Pedaco(fonte, inicio, duracao_no_video(inicio, fim), **mais)


@pytest.fixture(autouse=True)
def _tela_pequena(monkeypatch):
    # O tamanho não muda o que se mede aqui, e a 1080p a suíte levaria minutos.
    monkeypatch.setattr(emenda, "LARGURA", 320)
    monkeypatch.setattr(emenda, "ALTURA", 180)


@pytest.mark.asyncio
async def test_muitas_passagens_de_lives_diferentes_nao_deslizam(tmp_path):
    fontes = [
        _fonte(tmp_path / "a.mkv"),
        _fonte(tmp_path / "b d'água.mkv", tamanho="160x120", fps="60", taxa=44100, canais=1),
        _fonte(tmp_path / "c.mkv", tamanho="640x360", fps="30000/1001", taxa=22050),
    ]
    # Durações quebradas de propósito: o resto do arredondamento é o que se acumula.
    pedacos = [_pedaco(fontes[i % 3], 1.013 + i * 0.37, 3.127 + i * 0.41) for i in range(24)]
    saida, avancos = tmp_path / "video.mkv", []

    await emenda.emendar(pedacos, saida, avancos.append)

    assert _formato(saida) == (320, 180, "30/1", "yuv420p", "48000", 2)
    clarao, apitos = _clarao(saida, "tela"), _apitos(saida)
    assert len(apitos) > 40
    # O mais próximo, e não par a par: a emenda em cima de um clarão o parte em dois.
    distancias = [min(clarao, key=lambda c: abs(c - a)) - a for a in apitos]
    # Menos de um quadro.
    assert max(map(abs, distancias)) < 0.033
    # E o fim não está mais longe que o começo.
    assert sum(distancias[-20:]) / 20 == pytest.approx(sum(distancias[:20]) / 20, abs=0.012)
    # O fim do vídeo está onde a conta diz: é nela que a legenda se apoia.
    total = sum(p.duracao_seg for p in pedacos)
    assert len(_amostras(saida)) / TAXA == pytest.approx(total, abs=0.03)
    assert avancos == sorted(avancos) and avancos[-1] == 1.0
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        ["video.mkv", *(f.name for f in fontes)]
    )


@pytest.mark.asyncio
async def test_a_emenda_nao_estala(tmp_path):
    """Um tom contínuo cortado fora do zero daria um salto de amostra na emenda."""
    fonte = tmp_path / "tom.mkv"
    _rodar(
        [
            *("ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i"),
            *("color=black:s=64x64:r=30:d=10", "-f", "lavfi", "-i"),
            *("aevalsrc=0.7*cos(2*PI*200*t):s=48000:d=10", "-c:v", "libx264"),
            *("-c:a", "pcm_s16le", str(fonte)),
        ]
    )
    saida = tmp_path / "video.mkv"
    await emenda.emendar([_pedaco(fonte, 1.0012 + i, 1.9 + i) for i in range(5)], saida)
    som = _amostras(saida)
    maior_salto = max(abs(b - a) for a, b in zip(som, som[1:], strict=False))
    # O próprio tom anda no máximo 2*pi*200/48000 do pico por amostra; a folga é do AAC.
    assert maior_salto < 0.7 * 32768 * 0.0262 * 1.6


@pytest.mark.asyncio
async def test_a_copia_no_tempo_da_live_da_o_mesmo_que_a_live(tmp_path):
    live, copia = _fonte(tmp_path / "live.mkv"), tmp_path / "copia.mkv"
    await video_da_passagem.copiar(live, copia, 7.3, 11.3)
    da_live, da_copia = tmp_path / "1.mkv", tmp_path / "2.mkv"

    await emenda.emendar([_pedaco(live, 7.3, 11.3)], da_live)
    await emenda.emendar([_pedaco(copia, 7.3, 11.3)], da_copia)

    assert (
        _clarao(da_copia, "tela")
        == _clarao(da_live, "tela")
        == pytest.approx([0.7, 1.7, 2.7, 3.7], abs=0.034)
    )
    assert _apitos(da_copia) == pytest.approx(_apitos(da_live), abs=0.002)


@pytest.mark.asyncio
@pytest.mark.parametrize("de_copia", [False, True])
async def test_corrige_a_webcam_de_cada_live_com_o_atraso_dela(tmp_path, de_copia):
    pedacos = []
    # 1,4 é quase o maior atraso que se mede: a cópia precisa ter a imagem de depois do fim.
    for nome, atraso in (("a", 1.4), ("b", 0.3)):
        fonte = _fonte(tmp_path / f"{nome}.mkv", webcam_atrasada_seg=atraso)
        if de_copia:
            copia = tmp_path / f"copia_{nome}.mkv"
            await video_da_passagem.copiar(fonte, copia, 5.5, 9.5)
            fonte = copia
        imagem = ImagemAdiantada(5.5, 9.5, round(atraso * 1000), (0, 0, 160, 180))
        pedacos.append(_pedaco(fonte, 5.5, 9.5, imagens=(imagem,)))
    saida = tmp_path / "video.mkv"

    await emenda.emendar(pedacos, saida)

    esperado = [0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5]
    assert _clarao(saida, "tela") == pytest.approx(esperado, abs=0.034)
    assert _clarao(saida, "webcam") == pytest.approx(esperado, abs=0.034)
    assert _apitos(saida) == pytest.approx(esperado, abs=0.02)


@pytest.mark.asyncio
async def test_sem_espaco_no_disco_nem_comeca(tmp_path, monkeypatch):
    fonte = _fonte(tmp_path / "a.mkv")
    monkeypatch.setattr(emenda, "_livre_no_disco", lambda _pasta: 10_000_000)
    with pytest.raises(emenda.SemEspaco, match=r"precisa de .* GB livres.*há 0,0 GB"):
        await emenda.emendar([_pedaco(fonte, 1, 3)], tmp_path / "video.mkv")
    assert [p.name for p in tmp_path.iterdir()] == ["a.mkv"]


@pytest.mark.asyncio
async def test_a_falha_diz_qual_passagem_e_nao_deixa_resto(tmp_path):
    boa, ruim = _fonte(tmp_path / "a.mkv"), tmp_path / "ruim.mkv"
    ruim.write_bytes(b"isto nao e video")
    with pytest.raises(emenda.PassagemIlegivel) as erro:
        await emenda.emendar([_pedaco(boa, 1, 3), _pedaco(ruim, 1, 3)], tmp_path / "video.mkv")
    assert erro.value.posicao == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.mkv", "ruim.mkv"]


@pytest.mark.asyncio
async def test_recolhe_as_partes_que_o_app_encerrado_a_forca_deixou(tmp_path):
    fonte = _fonte(tmp_path / "a.mkv")
    sobra = tmp_path / "_montando_antiga"
    sobra.mkdir()
    (sobra / "parte_000.mkv").write_bytes(b"x")
    await emenda.emendar([_pedaco(fonte, 1, 2)], tmp_path / "video.mkv")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.mkv", "video.mkv"]
