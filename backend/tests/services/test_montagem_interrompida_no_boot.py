"""RN-69: o app fechado no meio da montagem a encontra em erro, com "Reiniciar", ao abrir."""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from app import main
from app.domain.passagem.video_montado import VideoMontado
from app.models import Projeto, StatusProjeto

from tests.routers.test_limpar_preserva_as_passagens import live_pronta, raiz, sessoes


@pytest.fixture
def boot(monkeypatch, tmp_path):
    """O boot de verdade, sem a configuração do canal nem as tarefas que não acabam."""
    monkeypatch.setattr(main, "install_log_controls", lambda: None)
    monkeypatch.setattr(main, "garantir_layout_de_canais", lambda: None)
    monkeypatch.setattr(main, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(main.settings, "assets_dir", str(tmp_path / "assets"))
    monkeypatch.setattr(main.settings_store, "inicializar", lambda _c: None)
    monkeypatch.setattr(main.channels_service, "migrar_identidades_para_banco", lambda: None)
    monkeypatch.setattr(main.AppSettingsService, "get", lambda: None)
    monkeypatch.setattr(main.editorial_skills_service, "migrar_skills_do_canal_ativo", lambda: None)
    monkeypatch.setattr(main.editorial_scaffolds, "migrar_scaffolds_do_canal_ativo", lambda: None)
    monkeypatch.setattr(main, "init_db", AsyncMock())
    monkeypatch.setattr(main.RemotionRenderService, "sincronizar_tarefas_concluidas", AsyncMock())
    monkeypatch.setattr(main, "fire_and_forget", lambda tarefa, **_k: tarefa.close())
    monkeypatch.setattr(main.encerramento, "encerrar_com_calma", AsyncMock())
    return lambda: main.lifespan(main.app)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "parou_em", [StatusProjeto.PENDENTE, StatusProjeto.BAIXANDO, StatusProjeto.TRANSCREVENDO]
)
async def test_a_montagem_cortada_volta_em_erro_que_se_reinicia(boot, sessoes, parou_em):
    async with sessoes() as db, db.begin():
        db.add(
            Projeto(
                id="v1",
                youtube_url="",
                status=parou_em,
                arquivo_video_path="video.mkv",
                montagem=VideoMontado("t1", "Platão", []).para_json(),
            )
        )
    async with boot():
        async with sessoes() as db:
            projeto = await db.get_one(Projeto, "v1")
    assert projeto.status == StatusProjeto.ERRO
    # Em `transcrevendo`, a recuperação das lives mandaria usar um botão que o recusa.
    assert projeto.erro_msg == "A montagem do vídeo foi interrompida antes do fim. Use 'Reiniciar'."
