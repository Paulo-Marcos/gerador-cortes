"""O lote do YouTube para se o canal ativo muda no meio (RN-31).

O upload lê o login do canal ativo a cada vídeo. Trocado o canal com o lote na fila, os cortes que
faltavam saíam no outro canal: a conta conferida passava a ser a dele, e a conferência deixava.
"""

import sys
import types
from pathlib import Path

import pytest

sys.modules.setdefault("auto_editor", types.SimpleNamespace())

from app.services import agenda_youtube_em_voo, export_bulk_queue
from app.services.export import ExportService


@pytest.fixture
def enviados(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    canal = {"ativo": Path("canal-a")}
    feitos: list[tuple[str, str]] = []

    async def subir(corte_id: str, scheduled_at: str | None = None) -> dict:
        feitos.append((corte_id, canal["ativo"].name))
        if corte_id == "c2":
            canal["ativo"] = Path("canal-b")
        return {"status": "ok"}

    servico = types.SimpleNamespace(YouTubeService=types.SimpleNamespace(upload_video=subir))
    monkeypatch.setitem(sys.modules, "app.services.youtube", servico)
    monkeypatch.setattr(export_bulk_queue, "active_channel_root", lambda: canal["ativo"])
    monkeypatch.setattr(ExportService, "_fila_youtube", {})
    monkeypatch.setattr(ExportService, "_bulk_upload_sem", None)
    return feitos


@pytest.mark.asyncio
async def test_o_que_falta_nao_sai_no_outro_canal(
    enviados: list[tuple[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    liberados: list[str] = []
    monkeypatch.setattr(agenda_youtube_em_voo, "liberar", liberados.append)

    agenda = [(f"c{n}", None) for n in range(1, 5)]
    await ExportService._run_youtube_upload_queue("p1", agenda, cleanup_delay=None)

    assert enviados == [("c1", "canal-a"), ("c2", "canal-a")]
    assert ExportService._fila_youtube["p1"] == {
        "c1": "concluido",
        "c2": "concluido",
        "c3": "erro",
        "c4": "erro",
    }
    assert liberados == ["c1", "c2", "c3", "c4"]


@pytest.mark.asyncio
async def test_com_o_mesmo_canal_o_lote_vai_ate_o_fim(enviados: list[tuple[str, str]]) -> None:
    await ExportService._run_youtube_upload_queue(
        "p1", [("c1", None), ("c3", None)], cleanup_delay=None
    )

    assert [corte for corte, _ in enviados] == ["c1", "c3"]
