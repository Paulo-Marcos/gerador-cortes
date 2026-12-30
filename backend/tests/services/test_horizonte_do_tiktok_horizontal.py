"""O TikTok só agenda até 10 dias à frente, também para o vídeo horizontal (RN-29).

`tiktok_horizontal` faltava na tabela de horizontes: a agenda propunha datas que
o seletor do Studio não tem, e o lote as aceitava.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from app.core import channel_paths
from app.domain.publicacao.publicacao import Plataforma
from app.routers import errors, shorts_lote
from app.services import escalonamento_do_lote, publicacao_lote, registro_do_lote
from fastapi import FastAPI
from fastapi.testclient import TestClient

SEGUNDA_10H = datetime(2030, 1, 7, 10, 0, tzinfo=timezone(timedelta(hours=-3)))


@pytest.fixture
def canal_sem_agenda(monkeypatch, tmp_path: Path):
    """Um canal que segue o padrão (três por dia) e não tem nada marcado."""
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: tmp_path / "settings.db")
    monkeypatch.setattr(channel_paths, "active_channel_root", lambda: tmp_path / "canal")

    async def _nada(_plataformas):
        return None

    monkeypatch.setattr(registro_do_lote, "ultimo_agendado", _nada)


@pytest.mark.asyncio
async def test_o_horizontal_que_passa_dos_dez_dias_fica_sem_data(canal_sem_agenda):
    """Fila grande, cinco por dia em dez dias (RN-84): cinquenta cabem, e o resto diz por quê."""
    muitos = [("corte", f"c{n}") for n in range(53)]

    linhas = await escalonamento_do_lote.prever(
        muitos, [Plataforma.TIKTOK_HORIZONTAL], agora=SEGUNDA_10H
    )

    sem_data = [linha for linha in linhas if not linha.agendar_para]
    assert len(sem_data) == 3
    assert all("10 dias" in linha.motivo for linha in sem_data)


def test_o_lote_recusa_horizontal_marcado_alem_dos_dez_dias(monkeypatch):
    async def _nao_pode_criar(**_):
        pytest.fail("o lote foi criado com uma data que o TikTok não aceita")

    monkeypatch.setattr(publicacao_lote, "criar", _nao_pode_criar)
    app = FastAPI()
    errors.registrar_tratadores(app)
    app.include_router(shorts_lote.router, prefix="/api/shorts")
    longe = (datetime.now() + timedelta(days=20)).strftime("%Y-%m-%dT14:30")
    item = {"alvo": "corte:c1", "plataforma": "tiktok_horizontal", "agendar_para": longe}

    resposta = TestClient(app).post(
        "/api/shorts/lote",
        json={"alvos": ["corte:c1"], "plataformas": ["tiktok_horizontal"], "agenda": [item]},
    )

    assert resposta.status_code == 422
    assert "10 dias" in resposta.json()["detail"]
