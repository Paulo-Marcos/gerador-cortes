"""RN-80 (D-1344): a nota do corte chega com cada motivo no ponto da live."""

import asyncio
import json
import os
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from app.domain.corte.avaliacao_bruto import AvaliacaoNormalizada
from app.infrastructure import trechos_do_bruto
from app.models import AvaliacaoBruto, Base, Corte, Projeto
from app.services import avaliacao_bruto as servico
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

NOTA = AvaliacaoNormalizada(
    nota=3,
    veredito="aceitavel",
    parecer="quase",
    apontamentos=[{"tipo": "repeticao", "gravidade": "leve", "momento": "00:35", "descricao": "x"}],
)


def _desvio(inicio: float, fim: float) -> dict:
    return {
        "inicio_hms": f"00:00:{inicio:06.3f}",
        "fim_hms": f"00:00:{fim:06.3f}",
        "inicio_seg": inicio,
        "fim_seg": fim,
        "motivo": "papo",
    }


@pytest_asyncio.fixture
async def fabrica(monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    criar = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(servico, "AsyncSessionLocal", criar)
    async with criar() as db:
        db.add(Projeto(id="p1", youtube_url="http://x", transcricao_raw="[]"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                titulo_proposto="Tema",
                tema_central="Economia",
                inicio_seg=0.0,
                fim_seg=100.0,
                inicio_hms="00:00:00.000",
                fim_hms="00:01:40.000",
                desvios=json.dumps([_desvio(30, 50)]),
                transcricao_final=json.dumps([{"start": 0.0, "texto": "fala"}]),
            )
        )
        await db.commit()
    yield criar
    await engine.dispose()


async def _mudar_o_corte(fabrica, **campos) -> None:
    async with fabrica() as db:
        await db.execute(update(Corte).where(Corte.id == "c1").values(**campos))
        await db.commit()


async def _avaliar() -> dict:
    return await servico.registrar_avaliacao(await servico.montar_contexto("c1"), NOTA)


def _ponto(avaliacao: dict) -> float | None:
    return avaliacao["apontamentos"][0]["live_seg"]


@pytest.mark.asyncio
async def test_a_nota_que_acaba_de_sair_ja_traz_o_ponto(fabrica):
    # 35 s do bruto, 2 s antes: passados os 30 s que ficaram, o resto está depois do buraco de 20 s.
    assert _ponto(await _avaliar()) == 53.0


@pytest.mark.parametrize(
    "mudanca",
    [
        {"desvios": json.dumps([_desvio(5, 15), _desvio(30, 50)])},
        # As três abaixo mantêm o número de emendas e o tempo removido (auditoria do #754).
        {"inicio_seg": 10.0},
        {"fim_seg": 90.0},
        {"desvios": json.dumps([_desvio(60, 80)])},
    ],
    ids=["outro trecho removido", "início andou", "fim andou", "removido trocado de lugar"],
)
@pytest.mark.asyncio
async def test_mexer_no_corte_depois_da_nota_nao_muda_o_ponto(fabrica, mudanca):
    await _avaliar()

    await _mudar_o_corte(fabrica, **mudanca)

    assert _ponto(await servico.ultima_avaliacao("c1")) == 53.0


@pytest.mark.asyncio
async def test_a_nota_nova_usa_os_trechos_novos_e_a_serie_guarda_os_de_cada_uma(fabrica):
    await _avaliar()
    await _mudar_o_corte(fabrica, inicio_seg=10.0)

    assert _ponto(await _avaliar()) == 63.0
    assert sorted(_ponto(a) for a in await servico.historico("c1")) == [53.0, 63.0]


@pytest.mark.asyncio
async def test_nota_de_antes_de_guardar_os_trechos_fica_sem_ponto_e_com_o_motivo(fabrica):
    await _avaliar()
    async with fabrica() as db:
        await db.execute(update(AvaliacaoBruto).values(trechos="[]"))
        await db.commit()

    avaliacao = await servico.ultima_avaliacao("c1")
    assert _ponto(avaliacao) is None
    assert avaliacao["apontamentos"][0]["momento"] == "00:35"


@pytest.mark.parametrize(("cortado_ha", "da_nota"), [(60, True), (-60, False)])
@pytest.mark.asyncio
async def test_a_nota_diz_se_e_do_bruto_em_disco(
    fabrica, tmp_path, monkeypatch, cortado_ha, da_nota
):
    bruto = tmp_path / "video.mp4"
    trechos_do_bruto.gravar(bruto, [(0.0, 100.0)])
    monkeypatch.setattr(servico, "bruto_em_disco", lambda *_: bruto)
    await _avaliar()
    cortado_em = (datetime.now(UTC) - timedelta(seconds=cortado_ha)).timestamp()
    os.utime(trechos_do_bruto.arquivo_do_registro(bruto), (cortado_em, cortado_em))

    assert (await servico.ultima_avaliacao("c1"))["do_bruto_atual"] is da_nota


@pytest.mark.asyncio
async def test_a_avaliacao_que_termina_depois_do_bruto_seguinte_continua_sendo_do_anterior(
    fabrica, tmp_path, monkeypatch
):
    bruto = tmp_path / "video.mp4"
    monkeypatch.setattr(servico, "bruto_em_disco", lambda *_: bruto)

    def cortar_o_bruto(depois_de: datetime) -> None:
        trechos_do_bruto.gravar(bruto, [(0.0, 100.0)])
        cortado_em = (depois_de.replace(tzinfo=UTC) + timedelta(milliseconds=1)).timestamp()
        os.utime(trechos_do_bruto.arquivo_do_registro(bruto), (cortado_em, cortado_em))

    # A IA ainda lê o primeiro quando o segundo é cortado; as duas notas saem, a velha por último.
    do_primeiro = await servico.montar_contexto("c1")
    cortar_o_bruto(do_primeiro.lido_em)
    assert (await servico.registrar_avaliacao(do_primeiro, NOTA))["do_bruto_atual"] is False
    assert (await servico.ultima_avaliacao("c1"))["do_bruto_atual"] is False

    await asyncio.sleep(0.02)
    do_segundo = await servico.montar_contexto("c1")
    nota_nova = await servico.registrar_avaliacao(do_segundo, NOTA)
    await servico.registrar_avaliacao(do_primeiro, NOTA)

    ultima = await servico.ultima_avaliacao("c1")
    assert (ultima["id"], ultima["do_bruto_atual"]) == (nota_nova["id"], True)


@pytest.mark.asyncio
async def test_com_os_blocos_reordenados_o_ponto_segue_a_ordem_em_que_tocam(fabrica):
    blocos = [{"inicio_seg": 50, "fim_seg": 100}, {"inicio_seg": 0, "fim_seg": 50}]
    await _mudar_o_corte(fabrica, desvios="[]", arranjo_blocos=json.dumps(blocos))

    assert _ponto(await _avaliar()) == 83.0


@pytest.mark.asyncio
async def test_sem_bruto_em_disco_nao_ha_nota_a_esperar(fabrica):
    await _avaliar()

    assert (await servico.ultima_avaliacao("c1"))["do_bruto_atual"] is True
