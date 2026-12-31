"""RN-81: o bruto dura o que a conta dos trechos diz, quadro a quadro.

Passa pela geração inteira (`gerar_bruto_via_worker`) com o ffmpeg de verdade: o papel do
worker é feito aqui, com as linhas do `.bat`. Cada quadro da fonte escreve o próprio número,
então quadro repetido, perdido ou fora do lugar aparece.
"""

import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from app.infrastructure import trechos_do_bruto
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam, build_bruto_pipeline
from app.infrastructure.render.imagem_adiantada import ImagemAdiantada
from app.infrastructure.trechos_do_bruto import SincroniaAplicada
from app.services import export as export_module
from app.services.bruto_defasado import bruto_ficou_para_tras, sincronia_ficou_para_tras
from app.services.capitulos_do_final import _emenda
from app.services.export import ExportService
from app.services.regioes_do_bruto import ultima_troca
from app.services.sincronia_do_bruto import _compor_por_parte, ler_partes_do_corte

from tests.services.test_gerar_bruto_d716 import Esteira, gerar

pytestmark = [
    pytest.mark.skipif(
        not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg não está no PATH"
    ),
    pytest.mark.integration,
]

LARGURA, ALTURA, BITS = 96, 32, 12
DURACAO = 50
PRAZO = 180


def _rodar(cmd, cwd=None) -> bytes:
    feito = subprocess.run(
        [str(c) for c in cmd], cwd=cwd, capture_output=True, timeout=PRAZO, check=False
    )
    assert feito.returncode == 0, feito.stderr[-1500:].decode(errors="replace")
    return feito.stdout


@pytest.fixture(scope="module")
def pasta_das_lives(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("lives_rn81")


def _live(pasta: Path, taxa: str, extensao: str, falha: str = "") -> Path:
    video = pasta / f"live_{taxa.replace('/', '_')}_{bool(falha)}.{extensao}"
    if not video.exists():
        numero = "if(eq(mod(floor(N/pow(2,floor(X/8))),2),1),235,16)"
        imagem = (
            f"color=s={LARGURA}x{ALTURA}:r={taxa},format=yuv420p,geq=lum='{numero}':cb=128:cr=128"
        )
        _rodar(
            ["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "lavfi", "-i", imagem]
            + ["-f", "lavfi", "-i", "sine=r=48000", "-t", DURACAO]
            + (["-vf", f"select='{falha}'", "-fps_mode", "vfr"] if falha else [])
            + ["-c:v", "libx264", "-preset", "ultrafast", "-g", 60, "-c:a", "aac", video]
        )
    return video


def _numeros(video: Path) -> list[int]:
    """O número escrito em cada quadro do arquivo."""
    cinza = _rodar(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", video, "-map", "0:v"]
        + ["-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    )
    linha = 16 * LARGURA
    return [
        sum((cinza[quadro + linha + 8 * bit + 4] > 128) << bit for bit in range(BITS))
        for quadro in range(0, len(cinza), LARGURA * ALTURA)
    ]


def _quadros_de(trechos, fps: float, fase: float) -> list[int]:
    """Os números da live que os trechos do registro dizem mostrar."""
    return [
        n % 2**BITS
        for ini, fim in trechos
        for n in range(round((ini - fase) * fps), round((fim - fase) * fps))
    ]


def _duracao(video: Path) -> float:
    return float(
        _rodar(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration"]
            + ["-of", "default=nw=1:nk=1", video]
        )
    )


def _fase(live: Path) -> float:
    """Quanto a imagem começa depois do arquivo: no MKV do ffmpeg 6, 21 ms; no do 9, zero."""

    def inicio(de: str) -> float:
        lido = _rodar(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries"]
            + [f"{de}=start_time", "-of", "default=nw=1:nk=1", live]
        )
        return float(lido)

    return inicio("stream") - inicio("format")


class EsteiraDeVerdade(Esteira):
    """A esteira da D-716 com o pipeline real e o ffmpeg no lugar do worker."""

    partes: str | None = None

    def __init__(self, monkeypatch, tmp_path, live: Path, desvios: list[tuple[float, float]]):
        super().__init__(monkeypatch, tmp_path)
        self.video = live
        self.corte.inicio_seg, self.corte.fim_seg = 1.013, 48.007
        self.corte.desvios = json.dumps(
            [{"inicio_seg": i, "fim_seg": f, "motivo": "teste"} for i, f in desvios]
        )
        self.corte.sincronia_por_parte = self.partes
        monkeypatch.setattr(export_module, "build_bruto_pipeline", build_bruto_pipeline)
        monkeypatch.setattr(export_module, "esperar_o_bruto", self._trabalhar)

        async def medir(caminho):
            return _duracao(caminho)

        monkeypatch.setattr(ExportService, "_probe_duracao", staticmethod(medir))

    async def _trabalhar(self, fila_dir: Path, job_id: str, **_):
        pedido = json.loads((fila_dir / f"req_{job_id}.json").read_text(encoding="utf-8"))
        pasta = Path(pedido["cwd"])
        if sys.platform == "win32":
            _rodar(pedido["cmd"], cwd=pasta)
        else:
            self._rodar_as_linhas(pasta)
        (fila_dir / f"res_{job_id}.json").write_text('{"status": "sucesso"}', encoding="utf-8")

    @staticmethod
    def _rodar_as_linhas(pasta: Path) -> None:
        for linha in (pasta / "job_bruto.bat").read_text(encoding="utf-8").splitlines():
            if "ffmpeg " in linha:
                comando = linha.replace("move /y ", "mv ").replace(">nul", "")
                _rodar(["bash", "-c", comando], cwd=pasta)


def _desvios(quantos: int) -> list[tuple[float, float]]:
    rnd, agora, saida = random.Random(81), 1.5, []
    for _ in range(quantos):
        agora += rnd.uniform(0.3, 1.3)
        fim = agora + rnd.uniform(0.11, 0.5)
        saida.append((round(agora, 3), round(fim, 3)))
        agora = fim
    return saida


async def _gerar(monkeypatch, tmp_path, live, desvios):
    esteira = EsteiraDeVerdade(monkeypatch, tmp_path, live, desvios)
    antes = (esteira.corte.inicio_seg, esteira.corte.fim_seg, esteira.corte.desvios)
    resultado = await gerar("c1")
    assert resultado["status"] == "pronto", resultado
    # A edição do operador não é reescrita (RN-10).
    assert (esteira.corte.inicio_seg, esteira.corte.fim_seg, esteira.corte.desvios) == antes
    return esteira, Path(resultado["clip_path"])


@pytest.mark.parametrize("extensao", ["mkv", "mp4"])
@pytest.mark.parametrize("taxa", ["30", "30000/1001", "60", "60000/1001"])
@pytest.mark.asyncio
async def test_o_arquivo_mostra_os_quadros_que_o_registro_diz(
    monkeypatch, tmp_path, pasta_das_lives, taxa, extensao
):
    live = _live(pasta_das_lives, taxa, extensao)
    esteira, bruto = await _gerar(monkeypatch, tmp_path, live, _desvios(24))

    trechos = trechos_do_bruto.ler_trechos(bruto)
    assert len(trechos) == 25
    # Antes: de +150 a +440 ms, que cresciam com as emendas.
    assert abs(_duracao(bruto) - sum(f - i for i, f in trechos)) < 0.02

    numerador, _, denominador = taxa.partition("/")
    fps = int(numerador) / int(denominador or 1)
    assert _numeros(bruto) == _quadros_de(trechos, fps, _fase(live))
    # Edição igual, bruto em dia: o ajuste não conta como mudança.
    assert bruto_ficou_para_tras(esteira.corte, esteira.projeto, bruto) is False
    esteira.corte.fim_seg -= 0.02
    assert bruto_ficou_para_tras(esteira.corte, esteira.projeto, bruto) is True


@pytest.mark.asyncio
async def test_com_a_webcam_corrigida_os_quadros_sao_os_mesmos(
    monkeypatch, tmp_path, pasta_das_lives
):
    # O segundo comando de corte (RN-56). A caixa não cobre os números.
    faixa = (0, 0, LARGURA, 8)

    async def corrigir(_corte, _projeto, _video, segmentos):
        return RemendoDaWebcam(faixa, (200,) * len(segmentos))

    monkeypatch.setattr(export_module, "preparar_remendo_da_webcam", corrigir)
    live = _live(pasta_das_lives, "30000/1001", "mkv")
    _, bruto = await _gerar(monkeypatch, tmp_path, live, _desvios(12))

    trechos = trechos_do_bruto.ler_trechos(bruto)
    assert abs(_duracao(bruto) - sum(f - i for i, f in trechos)) < 0.02
    assert _numeros(bruto) == _quadros_de(trechos, 30000 / 1001, _fase(live))


@pytest.mark.asyncio
async def test_a_parte_ajustada_a_mao_vale_do_primeiro_ao_ultimo_quadro_do_trecho(
    monkeypatch, tmp_path, pasta_das_lives
):
    # A parte começa e acaba nas bordas da edição; o trecho, num quadro ao lado. A colagem
    # aqui troca o quadro inteiro pelo de meio segundo depois: nenhum pode ficar para trás.
    async def ajustar(_corte, _projeto, _video, segmentos):
        colagens = tuple((ImagemAdiantada(i, f, 500, None),) for i, f in segmentos)
        return RemendoDaWebcam((0, 0, 8, 8), (0,) * len(segmentos), colagens)

    monkeypatch.setattr(export_module, "preparar_remendo_da_webcam", ajustar)
    live = _live(pasta_das_lives, "30", "mp4")
    _, bruto = await _gerar(monkeypatch, tmp_path, live, _desvios(12))

    trechos = trechos_do_bruto.ler_trechos(bruto)
    assert _numeros(bruto) == [n + 15 for n in _quadros_de(trechos, 30, _fase(live))]


@pytest.mark.asyncio
async def test_a_automatica_desligada_no_trecho_nao_volta_num_quadro_da_borda(
    monkeypatch, tmp_path, pasta_das_lives
):
    async def desligada(corte, _projeto, _video, segmentos):
        caixas = {"webcam": (0, 0, LARGURA, 8), "tela": (0, 0, LARGURA, 8), "imagem": None}
        atrasos = (500,) * len(segmentos)
        partes = ler_partes_do_corte(corte)
        return RemendoDaWebcam(
            caixas["webcam"], atrasos, _compor_por_parte(segmentos, atrasos, partes, 0, caixas)
        )

    monkeypatch.setattr(export_module, "preparar_remendo_da_webcam", desligada)
    parte = {"inicio_seg": 1.013, "fim_seg": 48.007, "atraso_ms": 0, "alvo": "webcam"}
    monkeypatch.setattr(EsteiraDeVerdade, "partes", json.dumps([parte]))
    live = _live(pasta_das_lives, "30", "mp4")
    esteira, bruto = await _gerar(monkeypatch, tmp_path, live, [])

    assert "overlay" not in (esteira.pasta_do_corte / "job_bruto.bat").read_text(encoding="utf-8")
    # E o registro não diz que ela agiu, nem o corte aparece como mudado.
    assert trechos_do_bruto.ler_sincronia(bruto) == SincroniaAplicada([parte], [])
    assert sincronia_ficou_para_tras(esteira.corte, bruto) is False


@pytest.mark.asyncio
async def test_o_que_segue_o_bruto_recebe_os_trechos_do_registro(
    monkeypatch, tmp_path, pasta_das_lives
):
    # Regiões, shorts e capítulos contam o tempo por aqui (RN-72, RN-73, RN-74).
    live = _live(pasta_das_lives, "30", "mkv")
    esteira, bruto = await _gerar(monkeypatch, tmp_path, live, _desvios(6))
    do_registro = trechos_do_bruto.ler_trechos(bruto)
    assert do_registro != trechos_do_bruto.ler_editados(bruto)
    assert ultima_troca(esteira.corte).novos == do_registro


@pytest.mark.asyncio
async def test_live_truncada_e_recusada_e_o_bruto_anterior_fica(
    monkeypatch, tmp_path, pasta_das_lives
):
    # O projeto diz 100 s, e o arquivo tem 50: o que falta é fala, e não arredondamento.
    esteira = EsteiraDeVerdade(monkeypatch, tmp_path, _live(pasta_das_lives, "30", "mkv"), [])
    esteira.corte.inicio_seg, esteira.corte.fim_seg = 20.0, 80.0
    esteira.projeto.duracao_segundos = 100
    esteira.pasta_do_corte.mkdir(parents=True)
    anterior = esteira.pasta_do_corte / "clip_raw_1.mkv"
    anterior.write_bytes(b"bom")

    resultado = await gerar("c1")

    assert resultado["status"] == "erro" and "divergente" in resultado["mensagem"]
    assert anterior.exists()


@pytest.mark.asyncio
async def test_a_correcao_da_duracao_medida_nao_corrige_em_dobro(
    monkeypatch, tmp_path, pasta_das_lives
):
    # #757: a sobra medida se reparte pelas emendas. No bruto novo não há sobra a repartir.
    live = _live(pasta_das_lives, "30", "mkv")
    _, bruto = await _gerar(monkeypatch, tmp_path, live, _desvios(24))
    trechos = trechos_do_bruto.ler_trechos(bruto)
    assert abs(_emenda(trechos, _duracao(bruto))) * len(trechos) < 0.02


@pytest.mark.asyncio
async def test_live_com_quadros_perdidos_dura_o_que_a_conta_diz(
    monkeypatch, tmp_path, pasta_das_lives
):
    # 29,6 de média em 30 declarados: a transmissão que engasga.
    live = _live(pasta_das_lives, "30", "mp4", falha="not(between(mod(n,300),50,53))")
    _, bruto = await _gerar(monkeypatch, tmp_path, live, _desvios(24))
    trechos = trechos_do_bruto.ler_trechos(bruto)
    assert "editados" in trechos_do_bruto.arquivo_do_registro(bruto).read_text(encoding="utf-8")
    assert abs(_duracao(bruto) - sum(f - i for i, f in trechos)) < 0.02


@pytest.mark.asyncio
async def test_live_de_taxa_muito_variavel_sai_como_antes(monkeypatch, tmp_path, pasta_das_lives):
    live = _live(pasta_das_lives, "60", "mp4", falha="lt(mod(n*7,20),11)")
    esteira, bruto = await _gerar(monkeypatch, tmp_path, live, _desvios(6))
    registro = json.loads(trechos_do_bruto.arquivo_do_registro(bruto).read_text(encoding="utf-8"))
    assert registro["trechos"][0][0] == 1.013 and registro["trechos"][-1][1] == 48.007
    assert bruto_ficou_para_tras(esteira.corte, esteira.projeto, bruto) is False


def test_o_registro_de_antes_continua_valendo_como_esta(tmp_path):
    bruto = tmp_path / "clip_raw_1.mkv"
    trechos_do_bruto.gravar(bruto, [(1.013, 3.4)])
    assert "editados" not in trechos_do_bruto.arquivo_do_registro(bruto).read_text(encoding="utf-8")
    assert trechos_do_bruto.ler_trechos(bruto) == trechos_do_bruto.ler_editados(bruto)
    assert trechos_do_bruto.ler_trechos(bruto) == [(1.013, 3.4)]
