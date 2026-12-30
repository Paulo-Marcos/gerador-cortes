"""RN-84: o que conta na fila, e quanto o ritmo sobe quando há vídeo sem data.

Um vídeo ocupa uma vaga só: o lote refeito e a pendência dispensada deixam linha no
banco, mas nenhum post a mais. E o ritmo sobe até resolver, não só até a divisão da
fila pela meta: vídeo sem data com o máximo ainda longe é a fila parada.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta, timezone

import pytest
import pytest_asyncio
from app.core import channel_paths
from app.domain.publicacao.escalonamento import (
    PADRAO_DO_PUBLICO,
    PADRAO_POR_DESTINO,
    EscalonamentoInvalido,
    ParametrosDoDestino,
    RitmoDaFila,
    validar_ritmo_da_fila,
)
from app.domain.publicacao.publicacao import Plataforma
from app.domain.publicacao.ritmo_da_fila import distribuir_fila_grande
from app.models import Base, PublicacaoShort
from app.services import agenda_youtube_em_voo, registro_do_lote
from app.services import escalonamento_do_lote as svc
from app.services.canal import escalonamento_settings as ajustes
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

FUSO = timezone(timedelta(hours=-3))
SEGUNDA_10H = datetime(2030, 1, 7, 10, 0, tzinfo=FUSO)
TIKTOK = Plataforma.TIKTOK
HORAS = ("16:00", "19:00", "22:00")


@pytest_asyncio.fixture
async def banco(monkeypatch, tmp_path):
    monkeypatch.setattr(channel_paths, "settings_db_path", lambda: tmp_path / "settings.db")
    monkeypatch.setattr(channel_paths, "active_channel_root", lambda: tmp_path / "canal-a")
    monkeypatch.setattr(agenda_youtube_em_voo, "_reservas", {})
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(registro_do_lote, "AsyncSessionLocal", factory)
    yield factory
    await engine.dispose()


def _dias(quantos: int, primeiro: int = 7) -> list[str]:
    return [f"2030-01-{d:02d}T{h}" for d in range(primeiro, primeiro + quantos) for h in HORAS]


async def _gravar(banco, datas: list[str], *, lote: int = 1, estado="sua_vez", **campos) -> None:
    """Um lote: o vídeo `v0` na primeira data, `v1` na segunda..."""
    async with banco() as db, db.begin():
        for n, data in enumerate(datas):
            quando = datetime.fromisoformat(data).replace(tzinfo=FUSO).astimezone(UTC)
            db.add(
                PublicacaoShort(
                    id=f"{lote}-{n}",
                    alvo_id=f"v{n}",
                    plataforma="tiktok",
                    estado=estado,
                    criado_em=datetime(2030, 1, 6, 12, lote),
                    agendado_para=quando.replace(tzinfo=None),
                    **campos,
                )
            )


def _videos(quantos: int, prefixo: str = "v") -> list[tuple[str, str]]:
    return [("short", f"{prefixo}{n}") for n in range(quantos)]


async def _agenda(alvos) -> list[str]:
    linhas = await svc.prever(alvos, [TIKTOK], agora=SEGUNDA_10H)
    return [linha.agendar_para for linha in linhas]


async def _frase(entrando: int, refeitos=()) -> str:
    [fila] = await svc.descrever_filas(
        ["tiktok"], entrando, refeitos=[alvo for _, alvo in refeitos], agora=SEGUNDA_10H
    )
    return fila.frase


def _por_dia(horas) -> list[int]:
    return [n for _, n in sorted(Counter(h[:10] for h in horas).items())]


# ─── Uma vaga por vídeo ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_pedir_de_novo_os_mesmos_videos_nao_dobra_a_fila(banco):
    await _gravar(banco, _dias(4))
    mesmos = _videos(12)

    assert _por_dia(await _agenda(mesmos)) == [3, 3, 3, 3]
    assert (await _frase(12, mesmos)).startswith("12 na fila, até qui 10/01, no ritmo normal")


@pytest.mark.asyncio
async def test_o_lote_refeito_vale_pela_data_mais_nova(banco):
    await _gravar(banco, _dias(4), lote=1)
    await _gravar(banco, _dias(4, primeiro=8), lote=2)

    assert (await _frase(0)).startswith("12 na fila, até sex 11/01")


@pytest.mark.asyncio
async def test_a_pendencia_dispensada_sai_da_fila(banco):
    await _gravar(banco, _dias(4), dispensada_em=datetime(2030, 1, 6, 15))
    novos = _videos(12, "novo")

    assert _por_dia(await _agenda(novos)) == [3, 3, 3, 3]
    assert (await _frase(12)).startswith("12 na fila, até qui 10/01, no ritmo normal")


@pytest.mark.asyncio
async def test_o_video_publicado_depois_nao_segura_a_vaga_da_pendencia_velha(banco):
    await _gravar(banco, _dias(4), lote=1)
    saiu = datetime(2030, 1, 6, 18)
    await _gravar(banco, _dias(4, primeiro=1), lote=2, estado="publicado", publicado_em=saiu)

    assert await _frase(0) == "Fila vazia."


@pytest.mark.asyncio
async def test_o_lote_antigo_que_publica_depois_tambem_encerra_a_pendencia_nova(banco):
    """O robô do lote 1 terminou quando o lote 2 já existia: é um post só."""
    saiu = datetime(2030, 1, 6, 18)
    await _gravar(banco, _dias(4), lote=1, estado="publicado", publicado_em=saiu)
    await _gravar(banco, _dias(4, primeiro=11), lote=2)

    assert (await _frase(0)).startswith("12 na fila, até qui 10/01")


@pytest.mark.asyncio
async def test_a_fila_curta_tambem_nao_parte_do_dispensado(banco):
    await _gravar(banco, _dias(4), dispensada_em=datetime(2030, 1, 6, 15))

    assert (await _agenda(_videos(3, "novo")))[0] == "2030-01-07T16:00"


@pytest.mark.asyncio
async def test_o_dispensado_que_saiu_mesmo_assim_segura_a_vaga(banco):
    """A vigília do robô viu a publicação depois da dispensa: o post existe na rede."""
    dispensado = datetime(2030, 1, 6, 15)
    saiu = datetime(2030, 1, 6, 18)
    await _gravar(banco, _dias(1), estado="publicado", publicado_em=saiu, dispensada_em=dispensado)

    assert (await _agenda(_videos(1, "novo")))[0] == "2030-01-08T16:00"


@pytest.mark.asyncio
async def test_o_video_republicado_ocupa_as_duas_datas(banco):
    """Os dois posts existem na rede: aqui não é repetição, são duas vagas."""
    saiu = datetime(2030, 1, 6, 18)
    await _gravar(banco, _dias(2), lote=1, estado="publicado", publicado_em=saiu)
    await _gravar(banco, _dias(2, primeiro=9), lote=2, estado="publicado", publicado_em=saiu)

    assert (await _frase(0)).startswith("12 na fila, até qui 10/01")


@pytest.mark.asyncio
async def test_o_que_saiu_hoje_conta_no_ritmo_de_hoje(banco):
    """Três posts já saíram: hoje só cabem mais dois, e não cinco."""
    await _gravar(
        banco,
        ["2030-01-07T07:00", "2030-01-07T08:00", "2030-01-07T09:00"],
        estado="publicado",
        publicado_em=datetime(2030, 1, 7, 12),
    )

    assert _por_dia(await _agenda(_videos(30, "novo")))[0] == 2


@pytest.mark.asyncio
async def test_o_extra_foge_do_que_o_mesmo_lote_propos_para_a_outra_fila(banco):
    """Os extras do vertical só existem na proposta: nem no banco, nem nas horas normais.

    A 6 por dia, sem olhar a proposta, os dois posts sairiam na mesma hora.
    """
    for destino in ("tiktok", "tiktok_horizontal"):
        ajustes.definir_controle_da_fila(
            destino,
            {"ligado": True, "meta_dias": 5, "maximo_por_dia": 6, "intervalo_extra_min": 60},
        )
    linhas = await svc.prever(
        _videos(40, "novo"), [TIKTOK, Plataforma.TIKTOK_HORIZONTAL], agora=SEGUNDA_10H
    )
    horas = [datetime.fromisoformat(linha.agendar_para) for linha in linhas]
    extras_do_vertical = [h for h in horas[:40] if f"{h:%H:%M}" not in HORAS]

    assert extras_do_vertical
    folgas = [abs(e - h) for e in extras_do_vertical for h in horas[40:]]
    assert min(folgas) >= timedelta(minutes=30)


# ─── O ritmo sobe até resolver ──────────────────────────────────────────────


def _distribuir(quantidade: int, parametros: ParametrosDoDestino, agora=SEGUNDA_10H):
    return distribuir_fila_grande(
        quantidade, parametros, PADRAO_DO_PUBLICO, agora=agora, ocupados=(), horizonte_dias=10
    )


def _com(**mudancas) -> ParametrosDoDestino:
    base = PADRAO_POR_DESTINO["tiktok"]
    campos = {
        "blocos": base.blocos,
        "itens_por_bloco": base.itens_por_bloco,
        "teto_por_dia": base.teto_por_dia,
        "intervalo_minimo_min": base.intervalo_minimo_min,
        "fila": RitmoDaFila(5, 5, 60),
    }
    return ParametrosDoDestino(**{**campos, **mudancas})


def test_meta_longa_nao_deixa_video_sem_data_com_o_maximo_longe():
    acelerada = _distribuir(45, _com(fila=RitmoDaFila(15, 5, 60)))

    assert all(vaga.agendamento for vaga in acelerada.vagas)
    assert acelerada.ritmo == 5


def test_com_poucos_dias_ativos_usa_o_maximo_antes_de_deixar_sem_data():
    acelerada = _distribuir(18, _com(dias_ativos=frozenset({0})))

    assert acelerada.ritmo == 5
    assert sum(1 for vaga in acelerada.vagas if vaga.agendamento is None) == 8


def test_de_noite_sobe_mais_um_degrau_para_caber_na_meta():
    """Às 21h hoje rende um post só: a 4 por dia não cabe, a 5 cabe."""
    acelerada = _distribuir(20, _com(), agora=datetime(2030, 1, 7, 21, 0, tzinfo=FUSO))

    assert acelerada.ritmo == 5
    assert acelerada.vagas[-1].agendamento.quando.date() == datetime(2030, 1, 11).date()


def test_quando_subir_nao_adianta_fica_no_menor_ritmo():
    """Extras a 250 min não cabem no meio dos blocos: 5 por dia renderia o mesmo que 4."""
    acelerada = _distribuir(20, _com(blocos=("16:00", "20:00"), fila=RitmoDaFila(5, 5, 250)))

    assert acelerada.ritmo == 4


def test_dias_ja_acelerados_nao_escondem_o_degrau_que_resolve():
    """Com 5 marcados em cada dia, 4 e 5 por dia rendem o mesmo: nada. A 6 há vaga."""
    parametros = _com(fila=RitmoDaFila(20, 8, 60))
    marcados = [
        datetime(2030, 1, dia, hora, 0, tzinfo=FUSO)
        for dia in range(7, 18)
        for hora in (15, 16, 18, 19, 22)
    ]

    acelerada = distribuir_fila_grande(
        6,
        parametros,
        PADRAO_DO_PUBLICO,
        agora=SEGUNDA_10H,
        ocupados=marcados,
        horizonte_dias=10,
    )

    assert acelerada.ritmo == 6
    assert all(vaga.agendamento for vaga in acelerada.vagas)


def test_bloco_que_atravessa_a_meia_noite_nao_cai_no_dia_inativo():
    parametros = _com(
        blocos=("23:00",),
        itens_por_bloco=3,
        teto_por_dia=3,
        intervalo_minimo_min=60,
        dias_ativos=frozenset(range(6)),
    )

    horas = [v.agendamento.quando for v in _distribuir(30, parametros).vagas if v.agendamento]

    assert horas == sorted(horas)
    assert 6 not in {hora.weekday() for hora in horas}


# ─── O que a tela diz e o que ela recusa ────────────────────────────────────


@pytest.mark.asyncio
async def test_sem_nada_entrando_a_frase_fala_do_que_ainda_vai_entrar(banco):
    """Os 30 já marcados saem a 3 por dia: dizer "até 5 por dia" deles seria falso."""
    await _gravar(banco, _dias(10))

    assert await _frase(0) == (
        "30 na fila, até qua 16/01. Fila grande: o que entrar agora ocupa os próximos dias, "
        "até 5 por dia (o normal é 3). O que já está marcado não muda."
    )


@pytest.mark.asyncio
async def test_a_frase_diz_o_ritmo_que_a_agenda_usou(banco):
    ajustes.definir_controle_da_fila(
        "tiktok",
        {"ligado": True, "meta_dias": 9, "maximo_por_dia": 5, "intervalo_extra_min": 60},
    )

    assert _por_dia(await _agenda(_videos(28, "novo")))[0] == 4
    assert "até 4 por dia" in await _frase(28)


@pytest.mark.parametrize(
    ("ritmo", "trecho"),
    [
        (RitmoDaFila(366, 5, 60), "meta da fila"),
        (RitmoDaFila(5, 51, 60), "máximo por dia"),
        (RitmoDaFila(5, 5, 10**15), "intervalo dos extras"),
    ],
)
def test_recusa_o_numero_grande_demais(ritmo, trecho):
    with pytest.raises(EscalonamentoInvalido, match=trecho):
        validar_ritmo_da_fila(ritmo)
