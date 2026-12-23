"""RN-57: falta da permissão de estatísticas é pendência do canal, não erro novo.

O defeito que o operador via: o canal conectado e publicando, e a cada entrada no
app um "Sync abortado" que mandava rodar um script no terminal.
"""

from __future__ import annotations

import asyncio

import pytest
import pytest_asyncio
from app.infrastructure import youtube_analytics
from app.main import app
from app.models import Base
from app.services import sincronizacao, youtube_auth
from app.services import youtube_stats as svc
from app.services.youtube_stats import YoutubeStatsService
from google.auth.exceptions import TransportError
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from tests.services import youtube_falso as falso


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    raiz = falso.montar_canais(monkeypatch, tmp_path)
    segredos = tmp_path / "client_secrets.json"
    for modulo in (youtube_auth, youtube_analytics):
        monkeypatch.setattr(modulo, "youtube_client_secrets_path", lambda: segredos)
    monkeypatch.setattr(youtube_auth, "_titulo_canal_autenticado", lambda _c: "Canal")
    monkeypatch.setattr(youtube_auth, "_estado", youtube_auth._EstadoFluxo())
    monkeypatch.setattr(sincronizacao, "_CANAL_DO_BOOT", "alfa")
    monkeypatch.setattr(svc, "_uma_sync_por_vez", asyncio.Lock())
    svc._limpar_falha()
    yield raiz
    svc._limpar_falha()


@pytest.fixture
def erros(monkeypatch):
    gritos = []
    monkeypatch.setattr(svc, "operational_error", lambda _e, msg, **_k: gritos.append(msg))
    return gritos


@pytest_asyncio.fixture
async def banco(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'stats.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(svc, "AsyncSessionLocal", fabrica)
    yield fabrica
    await engine.dispose()


@pytest.fixture
def youtube_responde(monkeypatch):
    upload = youtube_analytics.VideoUpload("v1", "Vídeo", 60.0, None)
    monkeypatch.setattr(youtube_analytics, "listar_uploads", lambda _c: ("UCalfa", [upload]))
    monkeypatch.setattr(youtube_analytics, "metricas_lifetime", lambda _c, **_k: {})


async def _status(banco) -> dict:
    async with banco() as db:
        return await YoutubeStatsService.status(db)


async def _ate(condicao, segundos: float = 5):
    async with asyncio.timeout(segundos):
        while not condicao():
            await asyncio.sleep(0.01)


# ── o selo da tela ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("escopos", "conectado", "falta"),
    [
        (None, False, False),
        (falso.TRES_ESCOPOS, True, False),
        (falso.SEM_ESTATISTICAS, True, True),
    ],
    ids=["sem_token", "completo", "sem_a_permissao"],
)
@pytest.mark.asyncio
async def test_a_rota_do_selo_distingue_conectado_de_sem_estatisticas(
    raiz, escopos, conectado, falta
):
    if escopos:
        falso.gravar_token(falso.token_de(raiz, "alfa"), escopos)

    async with AsyncClient(transport=ASGITransport(app), base_url="http://127.0.0.1") as cliente:
        corpo = (await cliente.get("/api/youtube/auth/status")).json()

    assert corpo["conectado"] is conectado
    assert corpo["sem_permissao_de_estatisticas"] is falta


def test_o_token_que_renova_continua_dizendo_o_que_falta(raiz, monkeypatch):
    falso.gravar_token(falso.token_de(raiz, "alfa"), falso.SEM_ESTATISTICAS, vencido=True)
    falso.renovacao_responde(monkeypatch)

    estado = youtube_auth.status()

    assert (estado["conectado"], estado["sem_permissao_de_estatisticas"]) == (True, True)


def test_renovacao_recusada_e_desconectado_e_nao_falta_de_permissao(raiz, monkeypatch):
    falso.gravar_token(falso.token_de(raiz, "alfa"), falso.SEM_ESTATISTICAS, vencido=True)
    falso.renovacao_responde(monkeypatch, status=400, corpo={"error": "invalid_grant"})

    estado = youtube_auth.status()

    assert (estado["conectado"], estado["sem_permissao_de_estatisticas"]) == (False, False)


# ── a pendência ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_boot_com_a_pendencia_nao_grita_e_ela_fica_visivel(raiz, banco, erros):
    """O defeito relatado: "toda vez que entro tem dado esse erro"."""
    falso.gravar_token(falso.token_de(raiz, "alfa"), falso.SEM_ESTATISTICAS)
    tarefa = asyncio.create_task(
        svc.sincronizar_periodicamente(espera_inicial_seg=0, intervalo_seg=0.01)
    )
    try:
        await _ate(lambda: svc._ultima_falha is not None)
        await asyncio.sleep(0.05)
    finally:
        tarefa.cancel()

    assert erros == []
    assert (await _status(banco))["falha"]["precisa_reautorizar"] is True


@pytest.mark.asyncio
async def test_a_pendencia_aparece_antes_da_primeira_rodada(raiz, banco):
    falso.gravar_token(falso.token_de(raiz, "alfa"), falso.SEM_ESTATISTICAS)

    falha = (await _status(banco))["falha"]

    assert falha["precisa_reautorizar"] is True
    assert falha["mensagem"] == youtube_analytics.FALTA_A_PERMISSAO


@pytest.mark.asyncio
async def test_a_pendencia_e_do_canal_ativo(raiz, banco):
    falso.gravar_token(falso.token_de(raiz, "alfa"), falso.SEM_ESTATISTICAS)
    falso.gravar_token(falso.token_de(raiz, "beta"), falso.TRES_ESCOPOS)
    await YoutubeStatsService.sincronizar()
    assert (await _status(banco))["falha"] is not None

    falso.ativar(raiz, "beta")
    assert (await _status(banco))["falha"] is None
    assert youtube_auth.status()["sem_permissao_de_estatisticas"] is False

    falso.ativar(raiz, "alfa")
    assert (await _status(banco))["falha"] is not None


@pytest.mark.asyncio
async def test_falha_real_continua_sendo_erro(raiz, banco, erros, monkeypatch):
    falso.gravar_token(falso.token_de(raiz, "alfa"), falso.TRES_ESCOPOS)

    def cair(_creds):
        raise youtube_analytics.YoutubeAnalyticsError("cota estourada")

    monkeypatch.setattr(youtube_analytics, "listar_uploads", cair)

    await YoutubeStatsService.sincronizar()

    assert len(erros) == 1
    assert (await _status(banco))["falha"]["precisa_reautorizar"] is False


@pytest.mark.asyncio
async def test_queda_de_rede_ao_renovar_e_erro_e_nao_pede_reconexao(
    raiz, banco, erros, monkeypatch
):
    """Reconectar não conserta internet fora do ar."""
    falso.gravar_token(falso.token_de(raiz, "alfa"), falso.TRES_ESCOPOS, vencido=True)
    falso.renovacao_responde(monkeypatch, erro=TransportError("sem rede"))

    await YoutubeStatsService.sincronizar()

    assert len(erros) == 1
    assert (await _status(banco))["falha"]["precisa_reautorizar"] is False


@pytest.mark.asyncio
async def test_renovacao_recusada_pede_reconexao(raiz, banco, erros, monkeypatch):
    falso.gravar_token(falso.token_de(raiz, "alfa"), falso.TRES_ESCOPOS, vencido=True)
    falso.renovacao_responde(monkeypatch, status=400, corpo={"error": "invalid_grant"})

    await YoutubeStatsService.sincronizar()

    falha = (await _status(banco))["falha"]
    assert falha["precisa_reautorizar"] is True
    assert "expirou" in falha["mensagem"]


# ── a mensagem ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("situacao", ["sem_token", "sem_a_permissao", "ilegivel", "recusada"])
def test_toda_mensagem_leva_a_tela_e_nao_ao_terminal(raiz, monkeypatch, situacao):
    token = falso.token_de(raiz, "alfa")
    if situacao == "sem_a_permissao":
        falso.gravar_token(token, falso.SEM_ESTATISTICAS)
    elif situacao == "ilegivel":
        token.write_text('{"refresh_token": "nao-pode-vazar"', encoding="utf-8")
    elif situacao == "recusada":
        falso.gravar_token(token, falso.TRES_ESCOPOS, vencido=True)
        falso.renovacao_responde(monkeypatch, status=400, corpo={"error": "invalid_grant"})

    with pytest.raises(youtube_analytics.YoutubeAnalyticsError) as falha:
        youtube_analytics.carregar_credenciais()

    texto = str(falha.value)
    assert "Configurações" in texto
    assert "auth_youtube.py" not in texto
    assert "nao-pode-vazar" not in texto


def test_a_mensagem_da_permissao_diz_o_que_segue_funcionando():
    assert "publicar vídeos continua funcionando" in youtube_analytics.FALTA_A_PERMISSAO
    assert "Reconectar YouTube" in youtube_analytics.FALTA_A_PERMISSAO


# ── depois de reconectar ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_reconectar_pela_rota_sincroniza_na_hora_e_o_aviso_some(
    raiz, banco, monkeypatch, youtube_responde
):
    """Tela → rota → login → sincronização, sem reiniciar nem esperar o dia seguinte."""
    falso.gravar_token(falso.token_de(raiz, "alfa"), falso.SEM_ESTATISTICAS)
    await YoutubeStatsService.sincronizar()
    assert (await _status(banco))["falha"] is not None
    falso.google_do_login(monkeypatch)
    monkeypatch.setattr(youtube_auth.settings, "youtube_oauth_port", _porta_livre())

    async with AsyncClient(transport=ASGITransport(app), base_url="http://127.0.0.1") as cliente:
        resposta = await cliente.post("/api/youtube/auth/conectar")
        assert resposta.json()["status"] == "iniciado"
        await _ate(lambda: svc._ultima_falha is None)

    estado = await _status(banco)
    assert estado["falha"] is None
    assert estado["total"] == 1


@pytest.mark.asyncio
async def test_sync_depois_do_login_que_falha_vira_aviso(raiz, erros, monkeypatch):
    async def explodir():
        raise RuntimeError("banco travado")

    monkeypatch.setattr(YoutubeStatsService, "sincronizar", staticmethod(explodir))

    svc.sincronizador_apos_login()()
    await _ate(lambda: svc._ultima_falha is not None)

    assert "banco travado" in svc._ultima_falha["mensagem"]
    assert len(erros) == 1


@pytest.mark.asyncio
async def test_canal_trocado_sem_reiniciar_nao_mistura_os_numeros(
    raiz, banco, erros, youtube_responde
):
    """O ponteiro já é do beta, mas o banco aberto ainda é o do alfa."""
    falso.gravar_token(falso.token_de(raiz, "beta"), falso.TRES_ESCOPOS)
    falso.ativar(raiz, "beta")

    resultado = await YoutubeStatsService.sincronizar()
    do_botao = await YoutubeStatsService.verificar_credenciais()

    assert resultado["status"] == do_botao["status"] == "erro"
    assert "Feche e abra o app" in do_botao["mensagem"]
    assert (await _status(banco))["total"] == 0
    assert erros == []


@pytest.mark.asyncio
async def test_duas_syncs_ao_mesmo_tempo_nao_duplicam_o_video(raiz, banco, youtube_responde):
    """O clique em "Sincronizar" pode cair em cima da que o login disparou."""
    falso.gravar_token(falso.token_de(raiz, "alfa"), falso.TRES_ESCOPOS)

    resultados = await asyncio.gather(*(YoutubeStatsService.sincronizar() for _ in range(3)))

    assert [r["status"] for r in resultados] == ["ok"] * 3
    assert (await _status(banco))["total"] == 1


def _porta_livre() -> int:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as livre:
        livre.bind(("localhost", 0))
        return livre.getsockname()[1]
