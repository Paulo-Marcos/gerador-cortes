"""O lote do YouTube para se o canal ativo muda no meio (RN-31).

O upload lê o login do canal ativo a cada vídeo. Trocado o canal com o lote na fila, os cortes que
faltavam saíam no outro canal: a conta conferida passava a ser a dele, e a conferência deixava.

A troca pede para fechar e abrir o app, então o fechamento com lote na fila também entra aqui.
"""

import asyncio
import sys
import types
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

sys.modules.setdefault("auto_editor", types.SimpleNamespace())

from app import main
from app.services import agenda_youtube_em_voo, encerramento, export_bulk_queue, tasks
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


def _boot_sem_disco(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """O boot de verdade, sem ler nem gravar a configuração desta máquina."""
    monkeypatch.setattr(main, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(main.settings, "assets_dir", str(tmp_path / "assets"))
    for dono, nome in (
        (main, "install_log_controls"),
        (main, "garantir_layout_de_canais"),
        (main.settings_store, "inicializar"),
        (main.channels_service, "migrar_identidades_para_banco"),
        (main.AppSettingsService, "get"),
        (main.editorial_skills_service, "migrar_skills_do_canal_ativo"),
        (main.editorial_scaffolds, "migrar_scaffolds_do_canal_ativo"),
        (main.cache_dos_perfis, "limpar_perfis_fechados"),
        (main.pasta_de_rerender, "varrer_sobras_de_rerender"),
    ):
        monkeypatch.setattr(dono, nome, lambda *_a, **_k: None)
    for dono, nome in (
        (main, "init_db"),
        (main.transcricao_interrompida, "destravar_transcricoes_interrompidas"),
        (main.RemotionRenderService, "sincronizar_tarefas_concluidas"),
        (main.youtube_stats, "sincronizar_periodicamente"),
    ):
        monkeypatch.setattr(dono, nome, AsyncMock())


@pytest.mark.asyncio
async def test_fechar_e_abrir_o_app_com_lote_na_fila_nao_envia_o_que_faltava(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A fila vive na memória: fechar cancela o lote, e abrir, já no outro canal, não o retoma."""
    canal = {"ativo": Path("canal-a")}
    tentados: list[tuple[str, str]] = []
    subindo = asyncio.Event()

    async def subir_sem_fim(corte_id: str, scheduled_at: str | None = None) -> dict:
        tentados.append((corte_id, canal["ativo"].name))
        subindo.set()
        await asyncio.Event().wait()
        return {"status": "ok"}

    servico = types.SimpleNamespace(
        YouTubeService=types.SimpleNamespace(upload_video=subir_sem_fim)
    )
    monkeypatch.setitem(sys.modules, "app.services.youtube", servico)
    monkeypatch.setattr(export_bulk_queue, "active_channel_root", lambda: canal["ativo"])
    monkeypatch.setattr(ExportService, "_fila_youtube", {})
    monkeypatch.setattr(ExportService, "_bulk_upload_sem", None)
    monkeypatch.setattr(agenda_youtube_em_voo, "_reservas", {})
    monkeypatch.setattr(encerramento, "_fechar_o_banco", AsyncMock())

    await ExportService.bulk_upload_youtube_impl("p1", ["c1", "c2", "c3"], [])
    await asyncio.wait_for(subindo.wait(), 5)
    canal["ativo"] = Path("canal-b")
    await encerramento.encerrar_com_calma(espera_seg=2)

    # O processo novo nasce com a memória vazia.
    ExportService._fila_youtube.clear()
    ExportService._bulk_upload_sem = None
    _boot_sem_disco(monkeypatch, tmp_path)
    async with main.lifespan(main.app):
        await asyncio.sleep(0.05)
        assert not [t for t in tasks._background_tasks if t.get_name().startswith("yt-upload-")]

    assert tentados == [("c1", "canal-a")]
    assert ExportService._fila_youtube == {}


@pytest.mark.asyncio
async def test_o_lote_que_esperava_a_vez_nao_sai_no_canal_trocado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Um lote sobe por vez: o segundo começa num canal e só ganha a vez depois da troca."""
    canal = {"ativo": Path("canal-a")}
    tentados: list[tuple[str, str]] = []
    subindo, terminar = asyncio.Event(), asyncio.Event()

    async def subir(corte_id: str, scheduled_at: str | None = None) -> dict:
        tentados.append((corte_id, canal["ativo"].name))
        subindo.set()
        await terminar.wait()
        return {"status": "ok"}

    servico = types.SimpleNamespace(YouTubeService=types.SimpleNamespace(upload_video=subir))
    monkeypatch.setitem(sys.modules, "app.services.youtube", servico)
    monkeypatch.setattr(export_bulk_queue, "active_channel_root", lambda: canal["ativo"])
    monkeypatch.setattr(ExportService, "_fila_youtube", {})
    monkeypatch.setattr(ExportService, "_bulk_upload_sem", None)
    monkeypatch.setattr(agenda_youtube_em_voo, "_reservas", {})

    rodar = ExportService._run_youtube_upload_queue
    primeiro = asyncio.create_task(rodar("p1", [("c1", None)], None))
    await asyncio.wait_for(subindo.wait(), 5)
    segundo = asyncio.create_task(rodar("p2", [("c2", None), ("c3", None)], None))
    await asyncio.sleep(0.05)
    canal["ativo"] = Path("canal-b")
    terminar.set()
    await asyncio.wait_for(asyncio.gather(primeiro, segundo), 5)

    assert tentados == [("c1", "canal-a")]
    assert ExportService._fila_youtube == {
        "p1": {"c1": "concluido"},
        "p2": {"c2": "erro", "c3": "erro"},
    }
