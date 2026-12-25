"""O operador lê na fila por que o envio parou: o canal ativo mudou no meio do lote (RN-31)."""

import sys
import types
from pathlib import Path

import pytest

sys.modules.setdefault("auto_editor", types.SimpleNamespace())

from app.domain.publicacao.conta_do_destino import CANAL_TROCADO
from app.domain.publicacao.publicacao import ModoPublicacao, Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.services import (
    agenda_youtube_em_voo,
    export_bulk_queue,
    itens_do_lote,
    jobs_globais,
    publicacao_destinos,
    publicacao_lote,
)
from app.services.export import ExportService
from app.services.itens_do_lote import ItemDoLote, Lote


@pytest.fixture
def canal(monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    ativo = {"ativo": Path("canal-a")}
    for modulo in (export_bulk_queue, itens_do_lote):
        monkeypatch.setattr(modulo, "active_channel_root", lambda: ativo["ativo"])
    monkeypatch.setattr(ExportService, "_fila_youtube", {})
    monkeypatch.setattr(ExportService, "_motivos_youtube", {})
    monkeypatch.setattr(ExportService, "_bulk_upload_sem", None)
    monkeypatch.setattr(agenda_youtube_em_voo, "_reservas", {})
    return ativo


def _subir_com(monkeypatch: pytest.MonkeyPatch, subir) -> None:
    servico = types.SimpleNamespace(YouTubeService=types.SimpleNamespace(upload_video=subir))
    monkeypatch.setitem(sys.modules, "app.services.youtube", servico)


def _erros_na_fila() -> dict[str, tuple[str, str]]:
    return {job.corte_id: (job.estado, job.erro) for job in jobs_globais._jobs_youtube()}


@pytest.mark.asyncio
async def test_a_fila_diz_que_o_corte_parou_pela_troca_e_o_que_fazer(
    canal: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def subir(corte_id: str, scheduled_at: str | None = None) -> dict:
        if corte_id == "c1":
            return {"status": "erro", "mensagem": "sem rede"}
        canal["ativo"] = Path("canal-b")
        return {"status": "ok"}

    _subir_com(monkeypatch, subir)
    agenda = [("c1", None), ("c2", None), ("c3", None)]
    await ExportService._run_youtube_upload_queue("p1", agenda, cleanup_delay=None)

    assert _erros_na_fila() == {
        "c1": ("erro", "Falha ao enviar o vídeo ao YouTube."),
        "c2": ("concluido", ""),
        "c3": ("erro", CANAL_TROCADO),
    }
    assert "publique de novo" in CANAL_TROCADO


@pytest.mark.asyncio
async def test_publicado_de_novo_o_corte_nao_guarda_o_motivo_antigo(
    canal: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def falhar(corte_id: str, scheduled_at: str | None = None) -> dict:
        return {"status": "erro", "mensagem": "sem rede"}

    _subir_com(monkeypatch, falhar)
    ExportService._parar_por_troca_de_canal("p1", ["c1"])
    assert _erros_na_fila()["c1"] == ("erro", CANAL_TROCADO)

    monkeypatch.setattr(export_bulk_queue, "fire_and_forget", lambda coro, name: coro.close())
    await ExportService.bulk_upload_youtube_impl("p1", ["c1"], [])
    assert _erros_na_fila()["c1"] == ("aguardando", "")
    await ExportService._run_youtube_upload_queue("p1", [("c1", None)], cleanup_delay=None)
    assert _erros_na_fila()["c1"] == ("erro", "Falha ao enviar o vídeo ao YouTube.")


@pytest.mark.asyncio
async def test_o_motivo_sai_da_memoria_junto_com_a_fila(canal: dict[str, Path]) -> None:
    ExportService._parar_por_troca_de_canal("p1", ["c1"])
    await ExportService._run_youtube_upload_queue("p1", [], cleanup_delay=0)
    assert ExportService._motivos_youtube == {}


class _Destino(publicacao_destinos.Destino):
    modo = ModoPublicacao.API
    plataforma = Plataforma.YOUTUBE_SHORTS


@pytest.mark.asyncio
@pytest.mark.parametrize("troca", [True, False])
async def test_o_lote_de_shorts_para_na_troca_e_diz_por_que(
    canal: dict[str, Path], monkeypatch: pytest.MonkeyPatch, troca: bool
) -> None:
    enviados: list[str] = []

    async def publicar(item: ItemDoLote, *_args: object) -> EstadoItem:
        enviados.append(item.alvo_id)
        item.estado = EstadoItem.PUBLICADO
        if troca:
            canal["ativo"] = Path("canal-b")
        return item.estado

    async def mudar(item: ItemDoLote, estado: EstadoItem, *, detalhe: str = "") -> None:
        item.estado, item.detalhe = estado, detalhe

    async def nenhum(_plataforma: Plataforma) -> int:
        return 0

    monkeypatch.setattr(publicacao_lote, "_publicar_item", publicar)
    monkeypatch.setattr(publicacao_lote, "_mudar", mudar)
    monkeypatch.setattr(publicacao_lote, "_publicados_hoje", nenhum)
    monkeypatch.setattr(publicacao_lote, "_destino_do_item", lambda *_a: _Destino())
    itens = [
        ItemDoLote("short", f"s{n}", Plataforma.YOUTUBE_SHORTS, f"Trecho {n}", f"r{n}")
        for n in (1, 2, 3)
    ]
    lote = Lote(id="l1", criado_em=publicacao_lote.datetime.utcnow(), itens=itens)

    await publicacao_lote._rodar_raia(lote, Plataforma.YOUTUBE_SHORTS)

    if not troca:
        assert enviados == ["s1", "s2", "s3"]
        return
    assert enviados == ["s1"]
    assert [(i.estado, i.detalhe) for i in itens[1:]] == [(EstadoItem.ERRO, CANAL_TROCADO)] * 2
    assert lote.terminou
