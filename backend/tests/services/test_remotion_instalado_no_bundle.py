"""O pacote (bundle) montado por um Remotion não serve para outro.

O CLI confere a versão do pacote e recusa a que não é a dele ("Incompatible site
... Found version: 11 - Required version: 12"). O lockfile diz a versão DECLARADA;
entre o `git pull` e o `npm ci` ele já é o novo e o `node_modules` ainda é o
antigo. O pacote montado nesse intervalo ficava com a chave do lockfile novo, e
todo render seguinte o reaproveitava.
"""

import json
from types import SimpleNamespace

import pytest
from app.services import capa_tiktok, palco_short_png, remotion_still, youtube_palco
from app.services.render import pipeline_render
from app.services.render import pipeline_render_helpers as helpers

VELHA, NOVA = "4.0.539", "4.0.551"


@pytest.fixture(autouse=True)
def cache_limpo():
    helpers.esquecer_fingerprint_em_cache()
    yield
    helpers.esquecer_fingerprint_em_cache()


@pytest.fixture
def renderer(tmp_path):
    """Um `video-renderer` já com o lockfile novo e o `node_modules` ainda antigo."""
    raiz = tmp_path / "video-renderer"
    (raiz / "src").mkdir(parents=True)
    (raiz / "src" / "index.ts").write_text("export {};", encoding="utf-8")
    (raiz / "package.json").write_text("{}", encoding="utf-8")
    (raiz / "package-lock.json").write_text(json.dumps({"remotion": NOVA}), encoding="utf-8")
    _instalar(raiz, "remotion", VELHA)
    _instalar(raiz, "@remotion/studio-shared", VELHA)
    return raiz


def _instalar(renderer, pacote, versao):
    pasta = renderer / "node_modules" / pacote
    pasta.mkdir(parents=True, exist_ok=True)
    manifesto = json.dumps({"name": pacote, "version": versao})
    (pasta / "package.json").write_text(manifesto, encoding="utf-8")


@pytest.mark.parametrize("pacote", ["remotion", "@remotion/studio-shared"])
def test_mesmo_lockfile_com_outro_remotion_instalado_muda_a_chave(renderer, pacote):
    """Sem zerar o cache em memória: a assinatura rápida também tem que notar.

    Um pacote de cada vez, porque um `npm ci` interrompido deixa os dois em
    versões diferentes.
    """
    antes = helpers.fingerprint_do_bundle(renderer)

    _instalar(renderer, pacote, NOVA)

    assert helpers.fingerprint_do_bundle(renderer) != antes


def test_reinstalar_a_mesma_versao_mantem_a_chave(renderer):
    antes = helpers.fingerprint_do_bundle(renderer)

    _instalar(renderer, "remotion", VELHA)

    assert helpers.fingerprint_do_bundle(renderer) == antes


def test_sem_node_modules_a_chave_continua_saindo(tmp_path):
    (tmp_path / "src").mkdir()

    assert len(helpers.fingerprint_do_bundle(tmp_path)) == 64


@pytest.mark.asyncio
async def test_overlay_nao_reaproveita_o_pacote_do_remotion_antigo(renderer, tmp_path, monkeypatch):
    montados = []

    async def montar(destino, _renderer_dir, *, label):
        destino.mkdir(parents=True, exist_ok=True)
        (destino / "index.html").write_text("pacote", encoding="utf-8")
        montados.append(label)

    configuracao = SimpleNamespace(
        log_level="info", render=SimpleNamespace(bundle_cache_enabled=True)
    )
    monkeypatch.setattr(pipeline_render.settings, "video_renderer_dir", str(renderer))
    monkeypatch.setattr(pipeline_render.AppSettingsService, "get", lambda: configuracao)
    monkeypatch.setattr(pipeline_render, "_executar_bundle_remotion", montar)

    do_antigo = await pipeline_render._preparar_bundle_overlay(tmp_path / "saida")
    _instalar(renderer, "remotion", NOVA)
    do_novo = await pipeline_render._preparar_bundle_overlay(tmp_path / "saida")
    de_novo = await pipeline_render._preparar_bundle_overlay(tmp_path / "saida")

    assert do_novo != do_antigo
    assert de_novo == do_novo
    assert len(montados) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("modulo", "achar_pacote"),
    [
        (youtube_palco, youtube_palco._pacote_do_palco),
        (palco_short_png, palco_short_png._pacote_do_palco),
        (
            remotion_still,
            lambda: remotion_still.pacote_da_versao_atual(capa_tiktok._PASTA_DOS_PACOTES),
        ),
    ],
    ids=["palco", "short", "capa"],
)
async def test_imagem_nao_reaproveita_o_pacote_do_remotion_antigo(
    renderer, monkeypatch, modulo, achar_pacote
):
    monkeypatch.setattr(modulo, "_RENDERER_DIR", renderer)
    do_antigo = await achar_pacote()

    _instalar(renderer, "remotion", NOVA)

    assert await achar_pacote() != do_antigo
