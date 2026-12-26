"""A região de layout segue o trecho da live em que foi marcada (RN-72).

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
from app.core import channel_paths
from app.domain.corte.youtube_layout import regioes_compartilhadas
from app.infrastructure import trechos_do_bruto
from app.models import Base, Corte, Projeto
from app.routers.cortes_helpers import _corte_to_dict, _ler_layout_youtube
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
    monkeypatch.setattr(channel_paths, "projetos_dir", lambda: tmp_path)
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


async def _marcada_no_bruto(bancada, *regioes) -> None:
    await bancada.gerar_bruto()
    await bancada.marcar(*(regioes or [comp(40, 60)]))


@pytest.mark.asyncio
async def test_remover_um_trecho_antes_leva_a_regiao_junto(bancada):
    await _marcada_no_bruto(bancada)
    assert await bancada.no_render() == [(1040, 1060)]

    await bancada.remover_trecho((1010, 1020))
    await bancada.gerar_bruto()

    assert await bancada.na_previa() == [(30, 50)]
    assert await bancada.no_render() == [(1040, 1060)]


@pytest.mark.asyncio
async def test_antes_de_regerar_a_regiao_fica_no_bruto_que_esta_na_tela(bancada):
    await _marcada_no_bruto(bancada)
    await bancada.remover_trecho((1010, 1020))
    assert await bancada.na_previa() == [(40, 60)]
    assert await bancada.no_render() == [(1040, 1060)]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("removido", "previa", "render"),
    [
        ((1035, 1065), [], []),
        ((1050, 1065), [(40, 50)], [(1040, 1050)]),
        ((1030, 1050), [(30, 40)], [(1050, 1060)]),
        ((1045, 1050), [(40, 55)], [(1040, 1045), (1050, 1060)]),
    ],
    ids=["contem", "corta-o-fim", "corta-o-comeco", "tira-o-miolo"],
)
async def test_remover_dentro_da_regiao_e_desfazer(bancada, removido, previa, render):
    await _marcada_no_bruto(bancada)
    await bancada.remover_trecho(removido)
    await bancada.gerar_bruto()
    assert await bancada.na_previa() == previa
    assert await bancada.no_render() == render

    await bancada.remover_trecho()
    await bancada.gerar_bruto()
    assert await bancada.na_previa() == [(40, 60)]
    assert await bancada.no_render() == [(1040, 1060)]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("bordas", "previa"),
    [
        ({"inicio_seg": 990.0}, [(50, 70)]),
        ({"inicio_seg": 1010.0}, [(30, 50)]),
        ({"fim_seg": 1090.0}, [(40, 60)]),
        ({"fim_seg": 1150.0}, [(40, 60)]),
    ],
)
async def test_mudar_as_bordas_do_corte(bancada, bordas, previa):
    await _marcada_no_bruto(bancada)
    await bancada.editar(**bordas)
    await bancada.gerar_bruto()
    assert await bancada.na_previa() == previa
    assert await bancada.no_render() == [(1040, 1060)]


@pytest.mark.asyncio
async def test_mover_bloco_leva_a_regiao_e_a_parte_se_o_bloco_a_partir(bancada):
    await _marcada_no_bruto(bancada, comp(40, 60, compartilhada={"telas": 1}))
    await arranjo_module.dividir("c1", 1050.0)
    await arranjo_module.mover("c1", 1, 0)
    await bancada.gerar_bruto()
    assert await bancada.na_previa() == [(0, 10), (90, 100)]
    assert await bancada.no_render() == [(1050, 1060), (1040, 1050)]
    layout = _ler_layout_youtube(await bancada.corte())
    assert [r["compartilhada"] for r in layout["regioes"]] == [{"telas": 1}] * 2

    await arranjo_module.restaurar("c1")
    await bancada.gerar_bruto()
    assert await bancada.na_previa() == [(40, 60)]


@pytest.mark.asyncio
async def test_dividir_antes_da_regiao_nao_deixa_ela_alem_do_fim(bancada):
    await _marcada_no_bruto(bancada)
    await CorteService.dividir_corte("c1", 1030.0)
    await bancada.gerar_bruto()
    assert await bancada.na_previa() == []


@pytest.mark.asyncio
async def test_juntar_com_o_primeiro_bruto_para_tras(bancada):
    await _marcada_no_bruto(bancada)
    await bancada.gerar_bruto("c2")
    await bancada.marcar(comp(10, 20), corte_id="c2")
    await bancada.remover_trecho((1010, 1020))

    await CorteService.juntar_cortes("c1", "c2")
    await bancada.gerar_bruto()

    assert await bancada.no_render() == [(1040, 1060), (1130, 1140)]


@pytest.mark.asyncio
async def test_juntar_guarda_a_regiao_que_estava_escondida(bancada):
    await _marcada_no_bruto(bancada)
    await bancada.remover_trecho((1035, 1065))
    await bancada.gerar_bruto()
    await CorteService.juntar_cortes("c1", "c2")
    await bancada.remover_trecho((1100, 1120))
    await bancada.gerar_bruto()
    assert await bancada.no_render() == [(1040, 1060)]


@pytest.mark.asyncio
async def test_regerar_muitas_vezes_nao_deriva(bancada):
    await _marcada_no_bruto(bancada, comp(40.123, 60.457), comp(70.001, 80.999))
    for corte in ((1010.333, 1020.777), (1001.1, 1003.35), (1041.017, 1043.29)) * 3:
        await bancada.remover_trecho(corte)
        await bancada.gerar_bruto()
        await bancada.gerar_bruto()
    await bancada.remover_trecho()
    await bancada.gerar_bruto()
    assert await bancada.na_previa() == [(40.123, 60.457), (70.001, 80.999)]


@pytest.mark.asyncio
async def test_a_tela_que_arredonda_nao_faz_a_regiao_andar(bancada):
    """A tela regrava todas as regiões com uma casa quando o operador mexe em uma."""
    await _marcada_no_bruto(bancada, comp(40, 60))
    await bancada.remover_trecho((1010.333, 1020.777))
    await bancada.gerar_bruto()
    [(ini, fim)] = await bancada.na_previa()
    await bancada.marcar(comp(round(ini, 1), round(fim, 1)))
    await bancada.remover_trecho()
    await bancada.gerar_bruto()
    assert await bancada.na_previa() == [(40, 60)]


@pytest.mark.asyncio
async def test_a_apagada_nao_volta_e_a_arrastada_vale_como_ficou(bancada):
    await _marcada_no_bruto(bancada, comp(40, 60), comp(70, 80))
    await bancada.remover_trecho((1010, 1020))
    await bancada.gerar_bruto()
    await bancada.marcar(comp(62, 70))  # apagou a primeira, arrastou o começo da segunda
    await bancada.remover_trecho()
    await bancada.gerar_bruto()
    assert await bancada.na_previa() == [(72, 80)]


@pytest.mark.asyncio
async def test_a_cascata_continua_parcial(bancada):
    """RN-10: trocar o bruto grava só as regiões; o resto do layout segue herdando."""
    await _marcada_no_bruto(bancada)
    await bancada.remover_trecho((1010, 1020))
    await bancada.gerar_bruto()
    assert set(_ler_layout_youtube(await bancada.corte())) == {"regioes"}


@pytest.mark.asyncio
async def test_a_edicao_salva_durante_a_geracao_nao_se_perde_nem_anda_duas_vezes(
    bancada, monkeypatch
):
    await _marcada_no_bruto(bancada)
    await bancada.remover_trecho((1010, 1020))
    renderizar = export_module._renderizar_no_worker

    async def _com_edicao_no_meio(*args):
        await bancada.marcar(comp(40, 60), comp(80, 90))
        return await renderizar(*args)

    monkeypatch.setattr(export_module, "_renderizar_no_worker", _com_edicao_no_meio)
    await bancada.gerar_bruto()

    assert await bancada.na_previa() == [(30, 50), (70, 80)]


@pytest.mark.asyncio
async def test_a_edicao_de_uma_tela_que_nao_viu_a_troca_e_levada(bancada):
    await _marcada_no_bruto(bancada)
    antigo = (await bancada.corte()).arquivo_clip_path
    await bancada.remover_trecho((1010, 1020))
    await bancada.gerar_bruto()
    novo = (await bancada.corte()).arquivo_clip_path

    regioes = [comp(40, 60), comp(80, 90)]
    await bancada.editar(layout_youtube={"regioes": regioes, "bruto_das_regioes": antigo})
    assert await bancada.na_previa() == [(30, 50), (70, 80)]
    assert "bruto_das_regioes" not in _ler_layout_youtube(await bancada.corte())

    regioes = [comp(30, 50), comp(70, 85)]
    await bancada.editar(layout_youtube={"regioes": regioes, "bruto_das_regioes": novo})
    assert await bancada.na_previa() == [(30, 50), (70, 85)]


@pytest.mark.asyncio
async def test_bruto_que_falha_nao_mexe_nas_regioes(bancada, monkeypatch):
    await _marcada_no_bruto(bancada)
    antes = await bancada.corte()
    await bancada.remover_trecho((1010, 1020))
    monkeypatch.setattr(ExportService, "_probe_duracao", AsyncMock(return_value=5.0))

    resultado = await ExportService.gerar_bruto_via_worker("c1")

    assert resultado["status"] == "erro"
    depois = await bancada.corte()
    assert (depois.layout_youtube, depois.layout_na_live) == (
        antes.layout_youtube,
        antes.layout_na_live,
    )


# ─── O que a tela diz ───────────────────────────────────────────────────────


async def _aviso(bancada):
    return _corte_to_dict(await bancada.corte())["aviso_das_regioes"]


@pytest.mark.asyncio
async def test_a_troca_diz_o_que_sumiu_e_o_que_encolheu(bancada):
    await _marcada_no_bruto(bancada, comp(10, 20), comp(40, 60))
    await bancada.remover_trecho((1005, 1025), (1050, 1065))
    await bancada.gerar_bruto()
    assert await _aviso(bancada) == {"sumiram": 1, "encolheram": 1, "sem_registro": False}

    await bancada.gerar_bruto()
    assert await _aviso(bancada) is None


@pytest.mark.asyncio
async def test_so_andar_ou_perder_um_silencio_nao_avisa(bancada):
    await _marcada_no_bruto(bancada)
    await bancada.remover_trecho((1010, 1020), (1048, 1052), (1059.5, 1062))
    await bancada.gerar_bruto()
    assert await _aviso(bancada) is None


@pytest.mark.asyncio
async def test_mexer_nas_regioes_dispensa_o_aviso(bancada):
    await _marcada_no_bruto(bancada, comp(10, 20), comp(40, 60))
    await bancada.remover_trecho((1005, 1025))
    await bancada.gerar_bruto()
    await bancada.editar(layout_youtube={"fundo": "topographic"})
    assert (await _aviso(bancada))["sumiram"] == 1
    await bancada.marcar(comp(30, 40))
    assert await _aviso(bancada) is None


@pytest.mark.asyncio
async def test_a_marca_de_cenas_validadas_fica(bancada):
    await _marcada_no_bruto(bancada)
    async with bancada.sessoes() as db:
        (await db.get(Corte, "c1")).cenas_validadas = 1
        await db.commit()
    await bancada.remover_trecho((1035, 1065))
    await bancada.gerar_bruto()
    assert (await bancada.corte()).cenas_validadas == 1


# ─── Os cortes que já existiam ──────────────────────────────────────────────


async def _como_antes_da_coluna(bancada) -> None:
    async with bancada.sessoes() as db:
        (await db.get(Corte, "c1")).layout_na_live = ""
        await db.commit()


@pytest.mark.asyncio
async def test_corte_de_antes_da_coluna_usa_o_registro_do_bruto_no_disco(bancada):
    await _marcada_no_bruto(bancada)
    await _como_antes_da_coluna(bancada)
    await bancada.remover_trecho((1010, 1020))
    await bancada.gerar_bruto()
    assert await bancada.na_previa() == [(30, 50)]


@pytest.mark.asyncio
async def test_bruto_sem_registro_deixa_a_regiao_onde_esta_e_avisa(bancada):
    await _marcada_no_bruto(bancada)
    await _como_antes_da_coluna(bancada)
    for registro in bancada.projetos.glob("p1/cortes/c1/*.trechos.json"):
        registro.unlink()
    await bancada.remover_trecho((1010, 1020))
    await bancada.gerar_bruto()
    assert await bancada.na_previa() == [(40, 60)]
    assert await _aviso(bancada) == {"sumiram": 0, "encolheram": 0, "sem_registro": True}

    # Daqui em diante o corte já sabe de onde vem.
    await bancada.remover_trecho()
    await bancada.gerar_bruto()
    assert await bancada.na_previa() == [(50, 70)]
