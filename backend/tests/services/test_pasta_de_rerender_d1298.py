"""A `tmp_rerender_*` que o backend cria e a varredura das que sobraram (D-1298)."""

import json
import logging
import os
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app import main
from app.services import export as export_module
from app.services import pasta_de_rerender
from app.services.pasta_de_rerender import varrer_sobras_de_rerender

_HORA = 3600


@pytest.fixture
def projetos(monkeypatch, tmp_path) -> Path:
    monkeypatch.setattr(pasta_de_rerender, "projetos_dir", lambda: tmp_path)
    return tmp_path


def _sobra(projetos: Path, corte_id: str, *, horas: float, sufixo: str = "9teyoqyi") -> Path:
    corte_dir = projetos / "p1" / "cortes" / corte_id
    pasta = corte_dir / f"tmp_rerender_{corte_id}_bruto_{sufixo}"
    pasta.mkdir(parents=True)
    (pasta / "part_000.mkv").write_bytes(b"x" * 1_500_000)
    _envelhecer(pasta, horas)
    return pasta


def _envelhecer(caminho: Path, horas: float) -> None:
    quando = time.time() - horas * _HORA
    os.utime(caminho, (quando, quando))


# ─── A varredura do boot ─────────────────────────────────────────────────────


def test_sobra_de_mais_de_24h_sai_e_o_log_diz_quantas_e_quantos_mb(projetos, caplog):
    pastas = [
        _sobra(projetos, "c1", horas=25),
        _sobra(projetos, "c1", horas=900, sufixo="gx0w92rw"),
    ]

    # WARNING: com o log do app em "disabled" (o padrão), INFO não aparece.
    with caplog.at_level(logging.WARNING):
        varrer_sobras_de_rerender()

    assert [p for p in pastas if p.exists()] == []
    assert "2 pasta(s)" in caplog.text and "3.0 MB" in caplog.text


def test_sobra_de_menos_de_24h_fica(projetos, caplog):
    pasta = _sobra(projetos, "c1", horas=23)

    varrer_sobras_de_rerender()

    assert pasta.exists() and caplog.text == ""


def test_pasta_de_job_ativo_fica_mesmo_velha(projetos):
    ativa = _sobra(projetos, "c1", horas=48)
    orfa = _sobra(projetos, "c2", horas=48)
    (projetos / "fila_remotion").mkdir()
    (projetos / "fila_remotion" / "req_c1_bruto.json").write_text("{}", encoding="utf-8")

    varrer_sobras_de_rerender()

    assert ativa.exists() and not orfa.exists()


def test_a_varredura_so_toca_nas_pastas_de_rerender(projetos):
    _sobra(projetos, "c1", horas=48)
    corte_dir = projetos / "p1" / "cortes" / "c1"
    ficam = [
        projetos / "p1" / "video.mkv",
        corte_dir / "clip_raw_1.mkv",
        corte_dir / "upload_ready" / "video.mp4",
        corte_dir / "shorts" / "short_1.mp4",
        corte_dir / "overlays" / "overlay_1.mov",
        corte_dir / "thumbnail.png",
        corte_dir / "tmp_rerender_anotacao.txt",
    ]
    for arquivo in ficam:
        arquivo.parent.mkdir(exist_ok=True)
        arquivo.write_bytes(b"x")
        _envelhecer(arquivo, 48)
        _envelhecer(arquivo.parent, 48)

    varrer_sobras_de_rerender()

    assert [a for a in ficam if not a.exists()] == []


def test_pasta_presa_nao_impede_as_outras(projetos, monkeypatch, caplog):
    presa = _sobra(projetos, "c1", horas=48)
    solta = _sobra(projetos, "c2", horas=48)
    apagar = pasta_de_rerender.shutil.rmtree

    def rmtree(caminho, *args, **kwargs):
        if Path(caminho) == presa:
            raise PermissionError("em uso")
        return apagar(caminho, *args, **kwargs)

    monkeypatch.setattr(pasta_de_rerender.shutil, "rmtree", rmtree)

    varrer_sobras_de_rerender()

    assert presa.exists() and not solta.exists()
    assert "em uso" in caplog.text and "1 pasta(s)" in caplog.text


def test_sem_projetos_nao_ha_o_que_varrer(projetos, caplog):
    varrer_sobras_de_rerender()

    assert caplog.text == ""


@pytest.mark.parametrize("falha", [None, OSError("disco fora")])
@pytest.mark.asyncio
async def test_o_boot_varre_e_sobe_mesmo_se_a_varredura_falhar(monkeypatch, tmp_path, falha):
    varridas = []

    def varrer():
        varridas.append(True)
        if falha:
            raise falha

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
    monkeypatch.setattr(
        main.transcricao_interrompida, "destravar_transcricoes_interrompidas", AsyncMock()
    )
    monkeypatch.setattr(main.RemotionRenderService, "sincronizar_tarefas_concluidas", AsyncMock())
    monkeypatch.setattr(main, "fire_and_forget", lambda tarefa, **_k: tarefa.close())
    monkeypatch.setattr(main.encerramento, "encerrar_com_calma", AsyncMock())
    monkeypatch.setattr(main.pasta_de_rerender, "varrer_sobras_de_rerender", varrer)

    async with main.lifespan(main.app):
        assert varridas == [True]


# ─── A pasta que o pedido do bruto cria ──────────────────────────────────────


@pytest.fixture
def pedido(monkeypatch, tmp_path):
    """Roda só a ida ao worker, com o pipeline dublado."""
    corte_dir = tmp_path / "p1" / "cortes" / "c1"
    corte_dir.mkdir(parents=True)
    criadas = []

    def pipeline(*, tmp_dir, **_k):
        criadas.append(Path(tmp_dir))
        return SimpleNamespace(files={}, cmd=["ffmpeg"], tmp_dir=tmp_dir)

    async def sem_espera(_segundos):
        return None

    monkeypatch.setattr(export_module, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(export_module, "build_bruto_pipeline", pipeline)
    monkeypatch.setattr("asyncio.sleep", sem_espera)

    async def pedir():
        return await export_module._renderizar_no_worker(
            "c1",
            Path("video.mkv"),
            corte_dir / "clip_raw_1.mkv",
            corte_dir,
            [(0.0, 1.0)],
            corte_dir / "DEBUG_gerar_bruto.log",
        )

    return SimpleNamespace(pedir=pedir, criadas=criadas, corte_dir=corte_dir, raiz=tmp_path)


@pytest.mark.asyncio
async def test_pedido_que_nao_chega_ao_worker_nao_deixa_a_pasta(pedido, monkeypatch):
    def disco_cheio(*_a):
        raise OSError("disco cheio")

    monkeypatch.setattr(export_module, "escrever_json_atomico", disco_cheio)

    with pytest.raises(OSError, match="disco cheio"):
        await pedido.pedir()

    assert len(pedido.criadas) == 1
    assert list(pedido.corte_dir.glob("tmp_rerender_*")) == []


@pytest.mark.asyncio
async def test_no_timeout_a_pasta_fica_para_o_worker_que_ainda_corta(pedido):
    """O backend desistiu, o ffmpeg não: apagar aqui derrubaria um job em andamento."""
    erro = await pedido.pedir()

    assert erro is not None and "Timeout" in erro["mensagem"]
    (pasta,) = pedido.criadas
    assert pasta.exists()
    # O nome é o que o worker usa para achar a pasta ao terminar.
    fila = pedido.raiz / "fila_remotion"
    enviado = json.loads((fila / "req_c1_bruto.json").read_text(encoding="utf-8"))
    assert pasta.name.startswith(f"tmp_rerender_{enviado['id']}_")
    assert Path(enviado["cwd"]) == pasta.parent
