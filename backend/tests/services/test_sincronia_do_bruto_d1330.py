"""D-1330: quando o bruto corrige a webcam, com que medida, e quando fica como está.

A medição de cada janela é trocada por curvas sintéticas; o corte e o vídeo são dublês.
O ffmpeg da correção é provado em `test_webcam_corrigida_no_bruto_d1330`.
"""

import asyncio
import json
import math
import types
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest
from app.domain.projeto.sincronia_da_live import LAG_MAX_QUADROS
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam
from app.services import export as export_module
from app.services import sincronia_da_live as da_live
from app.services import sincronia_do_bruto as do_bruto
from app.services.bruto_progress import BrutoProgress

from tests.services.test_gerar_bruto_d716 import Esteira

WEBCAM_NO_LAYOUT = {"x": 21, "y": 280, "w": 639, "h": 442}
GLOBAL = {
    "compartilhada": {
        "crop_facecam": WEBCAM_NO_LAYOUT,
        "crop_tela": {"x": 716, "y": 169, "w": 1095, "h": 669},
    }
}
WEBCAM = (14, 186, 426, 294)  # o retângulo acima num vídeo de 1280x720
DENTRO, FORA = (6000.0, 6020.0), (600.0, 640.0)


def _curva(lag):
    return tuple(
        (1.0 if k - LAG_MAX_QUADROS == lag else 0.0) + 0.05 * math.sin(k * 1.7)
        for k in range(2 * LAG_MAX_QUADROS + 1)
    )


def _medida(caixa=WEBCAM, versao=None, conclusiva=True, atraso_ms=733):
    return {
        "versao": da_live.VERSAO if versao is None else versao,
        "camadas": {
            "webcam": {
                "caixa": list(caixa),
                "conclusiva": conclusiva,
                "degraus": [{"inicio_seg": 5520.0, "fim_seg": 7920.0, "atraso_ms": atraso_ms}],
            },
            "tela": {
                "caixa": [476, 112, 730, 446],
                "conclusiva": True,
                "degraus": [{"inicio_seg": 0.0, "fim_seg": 9000.0, "atraso_ms": -183}],
            },
        },
    }


class Live:
    """Uma live de 160 min com a webcam 733 ms atrasada entre 90 e 130 min."""

    def __init__(self, monkeypatch, tmp_path, medida):
        self.video = tmp_path / "video.mkv"
        self.video.write_bytes(b"x")
        self.projeto = types.SimpleNamespace(
            id="p1",
            arquivo_video_path="",
            layout_youtube_padrao="{}",
            sincronia_da_live=json.dumps(medida) if medida else None,
        )
        self.corte = types.SimpleNamespace(
            id="c1", projeto_id="p1", audio_offset_ms=0, layout_youtube="{}"
        )
        self.janelas = 0
        self.passos_ao_medir: list[str] = []
        sessao = AsyncMock()
        sessao.get = AsyncMock(side_effect=lambda _m, _id: self.projeto)

        @asynccontextmanager
        async def fabrica():
            yield sessao

        def medir(_video, instante, caixa):
            self.janelas += 1
            self.passos_ao_medir = [
                p["chave"] for p in BrutoProgress.get("c1") if p["status"] == "rodando"
            ]
            atrasada = caixa == WEBCAM and 90 * 60 <= instante < 130 * 60
            return _curva(-25 if atrasada else -3)

        monkeypatch.setattr(da_live, "AsyncSessionLocal", fabrica)
        monkeypatch.setattr(da_live, "medir_janela", medir)
        monkeypatch.setattr(da_live, "probe_resolucao", AsyncMock(return_value=(1280, 720)))
        monkeypatch.setattr(da_live, "probe_duracao", AsyncMock(return_value=160 * 60 + 30.0))
        monkeypatch.setattr(da_live, "_layout_global", lambda: GLOBAL)
        monkeypatch.setattr(do_bruto, "probe_resolucao", AsyncMock(return_value=(1280, 720)))
        monkeypatch.setattr(
            do_bruto.AppSettingsService,
            "get",
            lambda: types.SimpleNamespace(
                youtube_layout_padrao_global=GLOBAL, log_level="disabled"
            ),
        )

    async def preparar(self, *segmentos):
        BrutoProgress.iniciar(self.corte.id)
        BrutoProgress.marcar(self.corte.id, "render", "rodando")
        return await do_bruto.preparar_remendo_da_webcam(
            self.corte, self.projeto, self.video, list(segmentos)
        )


@pytest.fixture
def live(monkeypatch, tmp_path):
    return lambda medida=None: Live(monkeypatch, tmp_path, medida)


# ─── o que corrige ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_cada_trecho_leva_o_atraso_do_seu_instante_na_live(live):
    caso = live(_medida())
    # Fora de ordem de propósito: o arranjo de blocos pode reordenar o corte (D-576).
    assert await caso.preparar(DENTRO, FORA, DENTRO) == RemendoDaWebcam(WEBCAM, (733, 0, 733))
    assert caso.janelas == 0


@pytest.mark.asyncio
async def test_o_trecho_que_atravessa_a_borda_segue_o_seu_meio(live):
    caso = live(_medida())
    remendo = await caso.preparar((5500.0, 5600.0), (5400.0, 5530.0))
    assert remendo.atrasos_ms == (733, 0)


@pytest.mark.asyncio
async def test_o_degrau_da_tela_nao_e_aplicado_sozinho(live):
    # A tela tem degrau na live quase toda; só a webcam conta (a tela é da D-1331).
    assert await live(_medida()).preparar(FORA) is None


@pytest.mark.asyncio
async def test_a_webcam_fica_onde_o_layout_do_corte_diz(live):
    caso = live(_medida())
    proprio = {"compartilhada": {"crop_facecam": {"x": 1200, "y": 600, "w": 600, "h": 420}}}
    caso.corte.layout_youtube = json.dumps(proprio)
    remendo = await caso.preparar(DENTRO)
    assert remendo.caixa_px == (800, 400, 400, 280)
    assert remendo.atrasos_ms == (733,)


# ─── o que não corrige ───────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("medida", [None, _medida()], ids=["sem-medida", "ja-medida"])
async def test_corte_ja_sincronizado_a_mao_fica_como_esta(live, medida):
    # O editor toca a live original: o ajuste do operador já cobre o atraso da câmera.
    caso = live(medida)
    caso.corte.audio_offset_ms = -120
    assert await caso.preparar(DENTRO) is None
    assert caso.janelas == 0


@pytest.mark.asyncio
async def test_medida_sem_sinal_nao_corrige(live):
    assert await live(_medida(conclusiva=False)).preparar(DENTRO) is None


@pytest.mark.asyncio
async def test_falha_na_medicao_nao_derruba_o_bruto(live, monkeypatch):
    caso = live()
    monkeypatch.setattr(da_live, "_medir", AsyncMock(side_effect=RuntimeError("cv2")))
    assert await caso.preparar(DENTRO) is None
    estados = {p["chave"]: p["status"] for p in BrutoProgress.get("c1")}
    assert estados["render"] == "rodando" and estados["sincronia"] == "erro"


# ─── quando mede ─────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_live_sem_medida_e_medida_antes_do_bruto_e_a_tela_mostra(live):
    caso = live()
    remendo = await caso.preparar(DENTRO, FORA)
    assert abs(remendo.atrasos_ms[0] - 733) <= 34 and remendo.atrasos_ms[1] == 0
    assert json.loads(caso.projeto.sincronia_da_live)["versao"] == da_live.VERSAO
    assert caso.passos_ao_medir == ["sincronia"]
    chaves = [p["chave"] for p in BrutoProgress.get("c1")]
    assert chaves.index("sincronia") == chaves.index("render") - 1
    estados = {p["chave"]: p["status"] for p in BrutoProgress.get("c1")}
    assert estados["sincronia"] == "concluido" and estados["render"] == "rodando"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "vencida",
    [_medida(caixa=(900, 40, 300, 200)), _medida(versao=1)],
    ids=["retangulo-mudou", "metodo-antigo"],
)
async def test_medida_vencida_e_refeita(live, vencida):
    caso = live(vencida)
    await caso.preparar(DENTRO)
    assert caso.janelas > 0
    assert json.loads(caso.projeto.sincronia_da_live)["camadas"]["webcam"]["caixa"] == list(WEBCAM)


@pytest.mark.asyncio
async def test_medida_em_dia_nao_mostra_o_passo_nem_mede(live):
    caso = live(_medida())
    await caso.preparar(DENTRO)
    assert caso.janelas == 0
    assert "sincronia" not in [p["chave"] for p in BrutoProgress.get("c1")]


@pytest.mark.asyncio
async def test_brutos_em_lote_da_mesma_live_medem_uma_vez(live):
    caso = live()
    remendos = await asyncio.gather(*(caso.preparar(DENTRO) for _ in range(3)))
    assert caso.janelas == 2 * 160  # uma janela por minuto em cada camada, uma vez só
    assert all(r == remendos[0] for r in remendos) and remendos[0] is not None


# ─── live atrasada do começo ao fim ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_live_atrasada_a_live_toda_sai_corrigida_e_nao_se_diz_sincronizada(live, monkeypatch):
    caso = live()
    monkeypatch.setattr(da_live, "medir_janela", lambda *_a: _curva(-25))
    remendo = await caso.preparar(DENTRO)
    assert abs(remendo.atrasos_ms[0] - 833) <= 34
    webcam = json.loads(caso.projeto.sincronia_da_live)["camadas"]["webcam"]
    assert abs(webcam["atraso_normal_ms"] - 833) <= 34
    resumo = da_live._resumo({"camadas": {"webcam": webcam}})
    assert "sincronizada" not in resumo and "+833 ms na live toda" in resumo


# ─── a esteira do bruto ──────────────────────────────────────────────────────


@pytest.fixture
def esteira(monkeypatch, tmp_path):
    esteira = Esteira(monkeypatch, tmp_path)
    esteira.remendo = None
    padrao = esteira._pipeline

    def pipeline(*, remendo=None, **kw):
        esteira.remendo = remendo
        return padrao(**kw)

    monkeypatch.setattr(export_module, "build_bruto_pipeline", pipeline)
    return esteira


@pytest.mark.asyncio
async def test_o_bruto_leva_a_correcao_ate_o_ffmpeg(esteira, monkeypatch):
    remendo = RemendoDaWebcam(WEBCAM, (733,))
    preparar = AsyncMock(return_value=remendo)
    monkeypatch.setattr(export_module, "preparar_remendo_da_webcam", preparar)
    assert (await export_module.ExportService.gerar_bruto_via_worker("c1"))["status"] == "pronto"
    assert esteira.remendo == remendo
    preparar.assert_awaited_once_with(
        esteira.corte, esteira.projeto, esteira.video, esteira.segmentos_pedidos
    )
