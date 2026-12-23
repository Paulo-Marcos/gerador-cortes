"""O serviço corrige o tempo da auto-legenda com o que o bruto registrou e mediu."""

import json

import pytest
import pytest_asyncio
from app.infrastructure import trechos_do_bruto
from app.models import Base, Corte, Projeto
from app.services import export
from app.services import transcricao_fiel as servico
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool


@pytest_asyncio.fixture
async def ambiente(monkeypatch, tmp_path):
    from app.core import channel_paths

    monkeypatch.setattr(channel_paths, "projetos_dir", lambda: tmp_path)
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(servico, "AsyncSessionLocal", factory)

    bruto = tmp_path / "p1" / "cortes" / "c1" / "clip_raw_1.mkv"
    bruto.parent.mkdir(parents=True)
    bruto.write_bytes(b"x")
    falas = [{"palavras": [{"texto": "oi", "inicio_seg": 5.0}, {"texto": "fim", "inicio_seg": 25}]}]
    async with factory() as db:
        db.add(Projeto(id="p1", youtube_url="u"))
        db.add(
            Corte(
                id="c1",
                projeto_id="p1",
                numero=1,
                inicio_seg=0.0,
                fim_seg=100.0,
                inicio_hms="00:00:00.000",
                fim_hms="00:01:40.000",
                arquivo_clip_path="cortes/c1/clip_raw_1.mkv",
                transcricao_final=json.dumps(falas),
                duracao_clip_seg=30.06,
                audio_offset_ms=100,
            )
        )
        await db.commit()
    yield bruto
    await engine.dispose()


async def _inicios() -> list[float]:
    transcricao = await servico.obter_do_corte("c1", permitir_asr=False)
    assert transcricao.fonte == servico.FONTE_AUTO_LEGENDA
    return [p.inicio_seg for p in transcricao.palavras]


@pytest.mark.asyncio
async def test_reparte_a_sobra_do_bruto_entre_as_partes(ambiente):
    trechos_do_bruto.gravar(ambiente, [(0.0, 10.0), (20.0, 30.0), (40.0, 50.0)])

    assert await _inicios() == [5.0, 25.04]


@pytest.mark.asyncio
async def test_vale_o_ajuste_de_audio_com_que_o_bruto_saiu_e_nao_o_de_hoje(ambiente):
    trechos_do_bruto.gravar(ambiente, [(0.0, 30.06)], audio_offset_ms=300)

    assert await _inicios() == [5.3, 25.3]


@pytest.mark.asyncio
async def test_bruto_de_antes_do_registro_usa_o_ajuste_do_corte(ambiente):
    assert await _inicios() == [5.1, 25.1]


@pytest.mark.asyncio
async def test_sem_bruto_em_disco_o_tempo_fica_o_planejado(ambiente):
    ambiente.unlink()

    assert await _inicios() == [5.0, 25.0]


def test_gerar_o_bruto_registra_o_ajuste_de_audio_aplicado(ambiente):
    corte = Corte(id="c1", projeto_id="p1", audio_offset_ms=-120)

    export._gravar_bruto_no_corte(corte, ambiente, 30.0, [(0.0, 30.0)])

    assert trechos_do_bruto.ler_audio_offset_ms(ambiente) == -120
    assert trechos_do_bruto.ler(ambiente) == [30.0]


@pytest.mark.parametrize("conteudo", ['{"duracoes": [30.0]}', "nao e json"])
def test_registro_antigo_ou_ilegivel_nao_tem_ajuste(ambiente, conteudo):
    trechos_do_bruto.arquivo_do_registro(ambiente).write_text(conteudo, encoding="utf-8")

    assert trechos_do_bruto.ler_audio_offset_ms(ambiente) is None
