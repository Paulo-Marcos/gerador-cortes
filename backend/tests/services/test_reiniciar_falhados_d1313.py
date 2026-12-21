"""D-1313: o "Reiniciar falhados" retoma cada live pela etapa dela.

O botão da Biblioteca aparece para qualquer live em erro, mas só pegava a que
estava sem vídeo, e sempre baixava de novo. Agora ele segue a mesma regra do
"Reiniciar" do card (D-1308). E a legenda sem fala (RN-47) deixou de contar como
transcrição: a live não volta a mandar ruído para a IA.
"""

import json
import sys

import pytest
import pytest_asyncio
from app import database
from app.core.channel_paths import resolver_do_projeto
from app.domain.projeto.retomada_da_live import EtapaDaRetomada, tem_transcricao_com_fala
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.models import Base, Projeto, StatusProjeto
from app.services import reinicio_da_live
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


def _legenda(texto: str) -> str:
    """Um minuto de fala com este texto."""
    return json.dumps([{"start": 0.0, "end": 60.0, "text": texto}])


_COM_FALA = _legenda("boa noite, pessoal, hoje a gente vai conversar sobre muita coisa " * 6)
_SEM_FALA = _legenda("[música] Fore! Língua estrangeira")


@pytest_asyncio.fixture
async def fabrica(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'p.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    f = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    original = database.AsyncSessionLocal
    for modulo in list(sys.modules.values()):
        if getattr(modulo, "AsyncSessionLocal", None) is original:
            monkeypatch.setattr(modulo, "AsyncSessionLocal", f)
    yield f
    await engine.dispose()


@pytest.fixture
def disparos(monkeypatch):
    nomes: list[str] = []

    def _registrar(coro, *, name=None):
        coro.close()
        nomes.append(name)

    monkeypatch.setattr(reinicio_da_live, "fire_and_forget", _registrar)
    return nomes


@pytest.fixture
def transcricoes(monkeypatch):
    """O "Refazer transcrição" sem YouTube; a live `sem-legenda` não tem como."""
    pedidos: list[str] = []

    async def _refazer(projeto, db):
        pedidos.append(projeto.id)
        if projeto.id == "sem-legenda":
            raise TranscricaoIndisponivelError("O YouTube ainda não publicou a legenda.")
        return {"message": "Comecei a transcrever o áudio no computador."}

    monkeypatch.setattr(reinicio_da_live, "refazer_transcricao_da_live", _refazer)
    return pedidos


async def _gravar(fabrica, projeto_id: str, *, video=False, **campos) -> None:
    campos.setdefault("status", StatusProjeto.ERRO)
    if video:
        campos["arquivo_video_path"] = "video.mkv"
        arquivo = resolver_do_projeto("video.mkv", projeto_id)
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_bytes(b"mkv")
    async with fabrica() as db:
        db.add(Projeto(id=projeto_id, youtube_url="https://youtu.be/live", **campos))
        await db.commit()


async def _status(fabrica, projeto_id: str) -> StatusProjeto:
    async with fabrica() as db:
        return (await db.get(Projeto, projeto_id)).status


@pytest.mark.asyncio
async def test_retoma_cada_live_em_erro_pela_etapa_dela(fabrica, disparos, transcricoes):
    await _gravar(fabrica, "com-video", video=True)
    await _gravar(fabrica, "com-fala", video=True, transcricao_raw=_COM_FALA)
    await _gravar(fabrica, "sem-nada")
    await _gravar(fabrica, "saudavel", status=StatusProjeto.ANALISADO)

    resposta = await reinicio_da_live.reiniciar_falhadas()

    assert resposta.total == 3
    assert sorted(resposta.ids) == ["com-fala", "com-video", "sem-nada"]
    assert transcricoes == ["com-video"]
    assert sorted(disparos) == ["reinicio-analise-com-fala", "reinicio-download-sem-nada"]
    assert await _status(fabrica, "saudavel") == StatusProjeto.ANALISADO
    assert resposta.message == (
        "Retomei 3 lives (1 pelo download, 1 pela transcrição, 1 pela análise)."
    )


@pytest.mark.asyncio
async def test_a_live_que_nao_da_nao_segura_as_outras(fabrica, disparos, transcricoes):
    await _gravar(fabrica, "sem-legenda", video=True, titulo_live="Live muda")
    await _gravar(fabrica, "sem-nada")

    resposta = await reinicio_da_live.reiniciar_falhadas()

    assert resposta.ids == ["sem-nada"]
    assert await _status(fabrica, "sem-legenda") == StatusProjeto.ERRO
    assert "1 pelo download" in resposta.message
    assert "Live muda: O YouTube ainda não publicou a legenda." in resposta.message


@pytest.mark.asyncio
async def test_sem_live_em_erro_diz_que_nao_ha_o_que_reiniciar(fabrica, disparos):
    resposta = await reinicio_da_live.reiniciar_falhadas()

    assert (resposta.total, resposta.ids) == (0, [])
    assert resposta.message == "Nenhuma live em erro para reiniciar."


@pytest.mark.parametrize("bruto", [_SEM_FALA, None, "[]", "isto não é json", '{"a": 1}'])
def test_transcricao_sem_fala_nao_serve(bruto):
    assert tem_transcricao_com_fala(bruto) is False


def test_transcricao_com_fala_serve():
    assert tem_transcricao_com_fala(_COM_FALA) is True


@pytest.mark.asyncio
async def test_sem_video_e_com_legenda_sem_fala_baixa_em_vez_de_chamar_a_ia(fabrica, disparos):
    await _gravar(fabrica, "so-ruido", transcricao_raw=_SEM_FALA)

    reiniciada = await reinicio_da_live.reiniciar_live("so-ruido")

    assert reiniciada.etapa == EtapaDaRetomada.BAIXAR
    assert disparos == ["reinicio-download-so-ruido"]


@pytest.mark.asyncio
async def test_com_video_e_legenda_sem_fala_refaz_a_transcricao(fabrica, disparos, transcricoes):
    await _gravar(fabrica, "so-ruido", video=True, transcricao_raw=_SEM_FALA)

    reiniciada = await reinicio_da_live.reiniciar_live("so-ruido")

    assert reiniciada.etapa == EtapaDaRetomada.TRANSCREVER
    assert transcricoes == ["so-ruido"]
    assert disparos == []
