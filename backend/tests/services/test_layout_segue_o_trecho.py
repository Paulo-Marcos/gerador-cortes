"""A região de layout segue o trecho da live em que foi marcada (RN-08).

O operador marca a região sobre o bruto. Um trecho removido antes dela encurta o
bruto seguinte, e a região ficava no segundo antigo, em cima de outro conteúdo.

Banco e serviços são os de verdade; só o FFmpeg é trocado. "O que o render mostra"
sai de `regioes_compartilhadas`, a função que monta o filtro, e volta para o tempo da
live pelos trechos do bruto gerado: é a prova de que o palco caiu na fala certa.
"""

import json
import types
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from app.domain.corte.youtube_layout import regioes_compartilhadas
from app.infrastructure import trechos_do_bruto
from app.models import Base, Corte, Projeto
from app.routers.cortes_helpers import _ler_layout_youtube
from app.services import arranjo as arranjo_module
from app.services import corte as corte_module
from app.services import export as export_module
from app.services.corte import AtualizarCorteDTO, CorteService
from app.services.export import ExportService
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


class Bancada:
    """Os gestos do operador sobre o corte de 1000 s a 1100 s da live."""

    def __init__(self, sessoes, projetos: Path):
        self.sessoes, self.projetos = sessoes, projetos

    async def corte(self, corte_id="c1") -> Corte:
        async with self.sessoes() as db:
            return await db.get(Corte, corte_id)

    async def editar(self, corte_id="c1", **campos) -> None:
        async with self.sessoes() as db:
            await CorteService.atualizar(db, corte_id, AtualizarCorteDTO(**campos))

    async def marcar(self, *regioes, corte_id="c1") -> None:
        await self.editar(corte_id, layout_youtube={"regioes": list(regioes)})

    async def remover_trecho(self, *trechos) -> None:
        desvios = [{"inicio_seg": i, "fim_seg": f, "motivo": "x"} for i, f in trechos]
        await self.editar(desvios=desvios)

    async def gerar_bruto(self, corte_id="c1") -> None:
        resultado = await ExportService.gerar_bruto_via_worker(corte_id)
        assert resultado["status"] == "pronto", resultado

    async def na_previa(self, corte_id="c1") -> list[tuple[float, float]]:
        layout = _ler_layout_youtube(await self.corte(corte_id))
        return [(r["inicio"], r["fim"]) for r in layout["regioes"]]

    async def no_render(self, corte_id="c1") -> list[tuple[float, float]]:
        """Os intervalos da LIVE que saem no palco compartilhado."""
        corte = await self.corte(corte_id)
        bruto = self.projetos / "p1" / "cortes" / corte_id / Path(corte.arquivo_clip_path).name
        trechos = trechos_do_bruto.ler_trechos(bruto)
        duracao = sum(f - i for i, f in trechos)
        da_live = []
        for regiao in regioes_compartilhadas(corte.layout_youtube, duracao):
            acumulado = 0.0
            for ini, fim in trechos:
                de = max(regiao["inicio"], acumulado)
                ate = min(regiao["fim"], acumulado + fim - ini)
                if ate > de:
                    da_live.append((ini + de - acumulado, ini + ate - acumulado))
                acumulado += fim - ini
        return da_live


def comp(inicio, fim, **extra):
    return {"inicio": inicio, "fim": fim, "modo": "compartilhada", **extra}


@pytest_asyncio.fixture
async def bancada(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'b.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessoes = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    for modulo in (corte_module, export_module, arranjo_module):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", sessoes)
    monkeypatch.setattr(export_module, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(corte_module, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(export_module.settings, "claude_auto_cenas_no_bruto", False)
    monkeypatch.setattr(export_module.settings, "claude_auto_shorts_no_bruto", False)
    monkeypatch.setattr(export_module, "_disparar_deteccao_de_segmentos", MagicMock())
    monkeypatch.setattr(export_module, "_salvaguarda_de_silencios", AsyncMock())
    monkeypatch.setattr(export_module, "preparar_remendo_da_webcam", AsyncMock(return_value=None))
    monkeypatch.setattr(ExportService, "_resolver_video_path", staticmethod(lambda *_a: Path("v")))
    monkeypatch.setattr(ExportService, "_probe_duracao", AsyncMock(return_value=None))
    monkeypatch.setattr(ExportService, "_aplicar_audio_offset", AsyncMock())
    relogio = iter(range(1, 1000))
    monkeypatch.setattr(
        export_module, "_caminho_do_novo_bruto", lambda d: d / f"clip_raw_{next(relogio)}.mkv"
    )

    def _worker(*, out_path, tmp_dir, **_k):
        Path(out_path).write_bytes(b"x" * 4096)
        corte_id = Path(out_path).parent.name
        fila = tmp_path / "fila_remotion"
        (fila / f"res_{corte_id}_bruto.json").write_text('{"status": "sucesso"}')
        return types.SimpleNamespace(files={}, cmd=["ffmpeg"], tmp_dir=str(tmp_dir))

    monkeypatch.setattr(export_module, "build_bruto_pipeline", _worker)
    fala = [{"start": s, "end": s + 5, "texto": f"fala {s}"} for s in range(900, 1300, 5)]
    async with sessoes() as db:
        db.add(Projeto(id="p1", youtube_url="u", transcricao_raw=json.dumps(fala)))
        for cid, numero, ini, fim in (("c1", 1, 1000.0, 1100.0), ("c2", 2, 1120.0, 1180.0)):
            db.add(
                Corte(
                    id=cid,
                    projeto_id="p1",
                    numero=numero,
                    titulo_proposto=cid,
                    inicio_seg=ini,
                    fim_seg=fim,
                )
            )
        await db.commit()
    yield Bancada(sessoes, tmp_path)
    await engine.dispose()


@pytest.mark.asyncio
async def test_remover_um_trecho_antes_leva_a_regiao_junto(bancada):
    await bancada.gerar_bruto()
    await bancada.marcar(comp(40, 60))
    assert await bancada.no_render() == [(1040, 1060)]

    await bancada.remover_trecho((1010, 1020))
    await bancada.gerar_bruto()

    assert await bancada.na_previa() == [(30, 50)]
    assert await bancada.no_render() == [(1040, 1060)]
