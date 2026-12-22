"""D-1323: a live medida sozinha grava os degraus de cada camada.

A sessão é dublê e a medição de cada janela é trocada por curvas sintéticas:
o que se prova aqui é o caminho (retângulos do layout, uma janela por minuto,
o que vai para o banco), não o Haar.
"""

import json
import math
import types
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest
from app.domain.projeto.sincronia_da_live import LAG_MAX_QUADROS
from app.services import sincronia_da_live as servico

GLOBAL = {
    "compartilhada": {
        "crop_facecam": {"x": 21, "y": 280, "w": 639, "h": 442},
        "crop_tela": {"x": 716, "y": 169, "w": 1095, "h": 669},
    }
}
WEBCAM = (14, 186, 426, 294)


def _curva(lag):
    # um pico no atraso pedido sobre um ruído fixo (sem ruído, pico/ruído não existe)
    return tuple(
        (1.0 if k - LAG_MAX_QUADROS == lag else 0.0) + 0.05 * math.sin(k * 1.7)
        for k in range(2 * LAG_MAX_QUADROS + 1)
    )


class Live:
    def __init__(self, monkeypatch, tmp_path, *, medida=None):
        video = tmp_path / "video.mkv"
        video.write_bytes(b"x")
        self.projeto = types.SimpleNamespace(
            id="p1",
            arquivo_video_path=str(video),
            layout_youtube_padrao="{}",
            sincronia_da_live=medida,
        )
        self.pedidas: list[tuple[float, tuple]] = []
        sessao = AsyncMock()
        sessao.get = AsyncMock(side_effect=lambda _m, _id: self.projeto)

        @asynccontextmanager
        async def fabrica():
            yield sessao

        def medir(_video, instante, caixa):
            self.pedidas.append((instante, caixa))
            if caixa != WEBCAM:
                return _curva(3)  # a tela, sempre no mesmo nível
            # a webcam: 25 quadros atrás da voz entre 90 e 130 min
            return _curva(-25 if 90 * 60 <= instante < 130 * 60 else -3)

        monkeypatch.setattr(servico, "AsyncSessionLocal", fabrica)
        monkeypatch.setattr(
            servico, "resolver_do_projeto", lambda valor, _id: tmp_path / "video.mkv"
        )
        monkeypatch.setattr(servico, "medir_janela", medir)
        monkeypatch.setattr(servico, "probe_resolucao", AsyncMock(return_value=(1280, 720)))
        monkeypatch.setattr(servico, "probe_duracao", AsyncMock(return_value=160 * 60 + 30.0))
        monkeypatch.setattr(servico, "_layout_global", lambda: GLOBAL)


@pytest.mark.asyncio
async def test_grava_o_degrau_da_webcam_e_a_tela_sincronizada(monkeypatch, tmp_path):
    live = Live(monkeypatch, tmp_path)
    medida = await servico.medir_sincronia_da_live("p1")

    gravada = json.loads(live.projeto.sincronia_da_live)
    assert gravada == medida
    webcam, tela = gravada["camadas"]["webcam"], gravada["camadas"]["tela"]
    assert webcam["caixa"] == list(WEBCAM)
    assert len(webcam["degraus"]) == 1
    assert abs(webcam["degraus"][0]["atraso_ms"] - 733) <= 34
    assert tela["degraus"] == []


@pytest.mark.asyncio
async def test_mede_uma_janela_por_minuto_em_cada_camada(monkeypatch, tmp_path):
    live = Live(monkeypatch, tmp_path)
    await servico.medir_sincronia_da_live("p1")
    por_camada = {}
    for instante, caixa in live.pedidas:
        por_camada.setdefault(caixa, []).append(instante)
    assert len(por_camada) == 2
    for instantes in por_camada.values():
        assert sorted(instantes) == [60.0 * i for i in range(1, 161)]


@pytest.mark.asyncio
async def test_live_ja_medida_nao_mede_de_novo(monkeypatch, tmp_path):
    guardada = {"versao": 1, "camadas": {}}
    live = Live(monkeypatch, tmp_path, medida=json.dumps(guardada))
    assert await servico.medir_sincronia_da_live("p1") == guardada
    assert live.pedidas == []


@pytest.mark.asyncio
async def test_refazer_mede_de_novo(monkeypatch, tmp_path):
    live = Live(monkeypatch, tmp_path, medida=json.dumps({"versao": 1, "camadas": {}}))
    medida = await servico.medir_sincronia_da_live("p1", refazer=True)
    assert live.pedidas
    assert medida["camadas"]["webcam"]["degraus"]


@pytest.mark.asyncio
async def test_sem_video_no_disco_nao_grava(monkeypatch, tmp_path):
    live = Live(monkeypatch, tmp_path)
    (tmp_path / "video.mkv").unlink()
    assert await servico.medir_sincronia_da_live("p1") is None
    assert live.projeto.sincronia_da_live is None
    assert live.pedidas == []


@pytest.mark.asyncio
async def test_live_sem_rosto_nao_se_diz_sincronizada(monkeypatch, tmp_path):
    live = Live(monkeypatch, tmp_path)
    monkeypatch.setattr(servico, "medir_janela", lambda *_a: None)
    medida = await servico.medir_sincronia_da_live("p1")
    assert live.projeto.sincronia_da_live
    assert not medida["camadas"]["webcam"]["conclusiva"]
    assert "sincronizada" not in servico._resumo(medida)
