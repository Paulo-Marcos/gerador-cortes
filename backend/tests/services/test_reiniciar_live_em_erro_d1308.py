"""D-1308: reiniciar a live em erro pelo próprio card, retomando de onde parou.

O caso da issue #570: uma live em ERRO que o operador não conseguia reiniciar. O
"Reiniciar falhados" aparece para qualquer live em erro, mas só pega a que está
SEM vídeo (`routers/projetos.py`, `reiniciar_downloads_falhados`). A que falhou
depois de baixar, na transcrição ou na análise, ficava presa: o card só oferecia
"Ver o que falhou".
"""

import json
import sys

import pytest
import pytest_asyncio
from app import database
from app.core.channel_paths import resolver_do_projeto
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.projeto.retomada_da_live import EtapaDaRetomada
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.models import Base, Corte, Projeto, StatusProjeto
from app.routers import reinicio_da_live as reinicio_router
from app.services import reinicio_da_live
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

_TRANSCRICAO = json.dumps([{"start": 0.0, "end": 3.0, "text": "boa noite, pessoal"}])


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
    """O que iria para o fundo: o nome da tarefa, sem rodar download nem IA."""
    nomes: list[str] = []

    def _registrar(coro, *, name=None):
        coro.close()
        nomes.append(name)

    monkeypatch.setattr(reinicio_da_live, "fire_and_forget", _registrar)
    return nomes


async def _gravar(fabrica, **campos) -> None:
    async with fabrica() as db:
        db.add(Projeto(youtube_url="https://youtu.be/live", status=StatusProjeto.ERRO, **campos))
        await db.commit()


async def _projeto(fabrica, projeto_id: str) -> Projeto:
    async with fabrica() as db:
        return await db.get(Projeto, projeto_id)


def _video_no_disco(projeto_id: str) -> None:
    video = resolver_do_projeto("video.mkv", projeto_id)
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"mkv")


@pytest.mark.asyncio
async def test_o_reiniciar_falhados_pega_a_live_que_ja_tem_o_video(fabrica, monkeypatch, disparos):
    """D-1313: o botão global segue a mesma regra do card."""
    await _gravar(fabrica, id="com-video", arquivo_video_path="video.mkv", erro_msg="falhou")
    _video_no_disco("com-video")

    async def _refazer(projeto, db):
        return {"message": "Comecei a transcrever o áudio no computador."}

    monkeypatch.setattr(reinicio_da_live, "refazer_transcricao_da_live", _refazer)

    resposta = await reinicio_router.reiniciar_downloads_falhados()

    assert resposta["total"] == 1
    assert resposta["ids"] == ["com-video"]
    # O vídeo fica onde estava, e nada é baixado de novo.
    assert (await _projeto(fabrica, "com-video")).arquivo_video_path == "video.mkv"
    assert disparos == []


@pytest.mark.asyncio
async def test_com_o_video_e_sem_transcricao_refaz_a_transcricao(fabrica, monkeypatch, disparos):
    await _gravar(
        fabrica,
        id="sem-transcricao",
        arquivo_video_path="video.mkv",
        transcricao_raw="[]",
        erro_msg="A transcrição foi interrompida pelo reinício do app.",
    )
    _video_no_disco("sem-transcricao")
    pedidos: list[str] = []

    async def _refazer(projeto, db):
        pedidos.append(projeto.id)
        return {"message": "Comecei a transcrever o áudio no computador."}

    monkeypatch.setattr(reinicio_da_live, "refazer_transcricao_da_live", _refazer)

    reiniciada = await reinicio_da_live.reiniciar_live("sem-transcricao")

    assert reiniciada.etapa == EtapaDaRetomada.TRANSCREVER
    assert pedidos == ["sem-transcricao"]
    assert "transcrever" in reiniciada.message
    projeto = await _projeto(fabrica, "sem-transcricao")
    # O vídeo, o ativo caro, fica onde estava.
    assert projeto.arquivo_video_path == "video.mkv"
    assert disparos == []


@pytest.mark.asyncio
async def test_sem_como_transcrever_responde_o_motivo(fabrica, monkeypatch, disparos):
    await _gravar(fabrica, id="sem-legenda", arquivo_video_path="video.mkv")
    _video_no_disco("sem-legenda")

    async def _refazer(projeto, db):
        raise TranscricaoIndisponivelError("O YouTube ainda não publicou a legenda.")

    monkeypatch.setattr(reinicio_da_live, "refazer_transcricao_da_live", _refazer)

    with pytest.raises(PedidoInvalido, match="ainda não publicou a legenda"):
        await reinicio_da_live.reiniciar_live("sem-legenda")


@pytest.mark.asyncio
async def test_com_a_transcricao_refaz_a_analise_sem_apagar_os_cortes(fabrica, disparos):
    await _gravar(
        fabrica,
        id="analise-falhou",
        arquivo_video_path="video.mkv",
        transcricao_raw=_TRANSCRICAO,
        erro_msg="A IA não respondeu.",
    )
    async with fabrica() as db:
        db.add(Corte(id="c1", projeto_id="analise-falhou", numero=1, inicio_seg=0, fim_seg=60))
        await db.commit()

    reiniciada = await reinicio_da_live.reiniciar_live("analise-falhou")

    assert reiniciada.etapa == EtapaDaRetomada.ANALISAR
    assert disparos == ["reinicio-analise-analise-"]
    projeto = await _projeto(fabrica, "analise-falhou")
    # Sai do erro na hora: um segundo clique não dispara outra análise.
    assert projeto.status == StatusProjeto.PRONTO
    assert projeto.erro_msg == ""
    assert projeto.transcricao_raw == _TRANSCRICAO
    async with fabrica() as db:
        assert await db.get(Corte, "c1") is not None


@pytest.mark.asyncio
async def test_sem_video_no_disco_e_sem_transcricao_baixa_de_novo(fabrica, disparos):
    # O caminho foi gravado, mas o arquivo não está lá: só resta baixar.
    await _gravar(
        fabrica,
        id="sem-nada",
        arquivo_video_path="video.mkv",
        transcricao_raw="[]",
        progresso_download=37.0,
        erro_msg="HTTP Error 403",
    )

    reiniciada = await reinicio_da_live.reiniciar_live("sem-nada")

    assert reiniciada.etapa == EtapaDaRetomada.BAIXAR
    assert disparos == ["reinicio-download-sem-nada"]
    projeto = await _projeto(fabrica, "sem-nada")
    assert projeto.status == StatusProjeto.PENDENTE
    assert projeto.erro_msg == ""
    assert projeto.arquivo_video_path == ""
    assert projeto.progresso_download == 0


@pytest.mark.asyncio
async def test_so_a_live_em_erro_se_reinicia(fabrica, disparos):
    async with fabrica() as db:
        db.add(Projeto(id="ok", youtube_url="https://youtu.be/x", status=StatusProjeto.ANALISADO))
        await db.commit()

    with pytest.raises(PedidoInvalido, match="analisado"):
        await reinicio_da_live.reiniciar_live("ok")
    assert disparos == []


@pytest.mark.asyncio
async def test_live_que_nao_existe(fabrica, disparos):
    with pytest.raises(NaoEncontrado):
        await reinicio_da_live.reiniciar_live("nao-existe")
