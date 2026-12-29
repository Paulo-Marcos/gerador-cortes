"""O ajuste de sincronia do short: gravar, avisar e chegar ao render (RN-88)."""

import json
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.short.arranjo_short import de_chave, montar_modelo
from app.domain.short.palco_short import montar_plano
from app.domain.short.sincronia_automatica import Situacao
from app.infrastructure import trechos_do_bruto
from app.models import Corte, Projeto, Short
from app.routers.sincronia_do_short import AutomaticoDoShort
from app.services import palco_shorts, sincronia_do_short
from app.services.render import render_short
from app.services.shorts_do_bruto import janelas_de
from app.services.shorts_progress import ShortsProgress
from app.services.sincronia_da_live import VERSAO

from tests.services.test_layout_segue_o_trecho import bancada  # noqa: F401 — fixture
from tests.services.test_short_segue_o_trecho import fabrica as fabrica_do_short  # noqa: F401

pytestmark = pytest.mark.asyncio


@pytest.fixture
def fabrica(fabrica_do_short, monkeypatch):  # noqa: F811
    """A bancada do short, com estes serviços lendo o banco dela."""
    for modulo in (sincronia_do_short, render_short, palco_shorts):
        monkeypatch.setattr(modulo, "AsyncSessionLocal", fabrica_do_short.b.sessoes)
    return fabrica_do_short


async def _comando(fabrica, monkeypatch, tmp_path):
    """O recorte que o render pediria, montado pelo contexto de verdade."""

    async def medir(_):
        return render_short.Resolucao(1920, 1080)

    monkeypatch.setattr(render_short, "_medir", medir)
    contexto = await render_short._montar_contexto("s1")
    inicio, fim = contexto.cortes_do_bruto[0]
    comando = render_short._comando_do_quadro(
        contexto, tmp_path / "s.mp4", inicio_seg=inicio, duracao_seg=fim - inicio, com_filtro=False
    )
    return contexto, [str(c) for c in comando]


async def test_o_short_nasce_sem_ajuste(fabrica):
    await fabrica.marcar()
    lido = await sincronia_do_short.obter_ajuste("s1")
    assert 0 < lido["caixa_da_webcam"]["w"] < 1
    assert lido == {
        "modo": "automatico",
        "atraso_ms": None,
        "alvo": "webcam",
        "maximo_ms": 1500,
        "automatico": {"situacao": "sem_live", "atraso_ms": 0, "pedacos": []},
        "caixa_da_webcam": lido["caixa_da_webcam"],
        "outros": {"mudam": 0, "renderizados": 0},
        "bruto_mudou": False,
        "video": None,
        "video_desatualizado": False,
    }


async def test_o_ajuste_gravado_chega_ao_render(fabrica, monkeypatch, tmp_path):
    await fabrica.marcar()
    _, antes = await _comando(fabrica, monkeypatch, tmp_path)
    assert antes.count("-i") == 1

    gravado = await sincronia_do_short.ajustar("s1", 200, "webcam")

    assert (gravado["atraso_ms"], gravado["alvo"]) == (200, "webcam")
    contexto, depois = await _comando(fabrica, monkeypatch, tmp_path)
    assert depois.count("-i") == 2 and "crop=" in depois[depois.index("-filter_complex") + 1]
    assert contexto.imagem.pedacos[0].caixa_px is not None
    # A janela do short, que manda na voz e na legenda, não anda.
    assert janelas_de(await fabrica.short()) == [(40, 60)]


async def test_a_imagem_toda_nao_tem_retangulo(fabrica, monkeypatch, tmp_path):
    await fabrica.marcar()
    await sincronia_do_short.ajustar("s1", -120, "imagem")
    contexto, _ = await _comando(fabrica, monkeypatch, tmp_path)
    assert [(p.caixa_px, p.atraso_ms) for p in contexto.imagem.pedacos] == [(None, -120)]


@pytest.mark.parametrize("volta", [None, 0])
async def test_tirar_o_ajuste_volta_ao_bruto(fabrica, monkeypatch, tmp_path, volta):
    await fabrica.marcar()
    await sincronia_do_short.ajustar("s1", 200, "webcam")
    assert (await sincronia_do_short.ajustar("s1", volta, "webcam"))["atraso_ms"] is volta
    _, comando = await _comando(fabrica, monkeypatch, tmp_path)
    assert comando.count("-i") == 1


async def test_o_video_pronto_avisa_ate_renderizar_de_novo(fabrica, tmp_path):
    await fabrica.renderizado()
    assert not (await sincronia_do_short.obter_ajuste("s1"))["video_desatualizado"]
    # "Como está" é o que o vídeo já mostra: nada a refazer.
    assert not (await sincronia_do_short.ajustar("s1", 0, "webcam"))["video_desatualizado"]
    assert (await sincronia_do_short.ajustar("s1", 200, "webcam"))["video_desatualizado"]

    saiu = render_short.ResultadoRender(
        arquivo=tmp_path / "s.mp4",
        caminho_relativo="s.mp4",
        fonte_legenda="",
        palavras=0,
        sincronia=json.dumps(
            {"modo": "manual", "alvo": "webcam", "situacao": "", "atraso_ms": 200}
            | {"pedacos": [[40, 60, 200]], "conferencia": None}
        ),
    )
    await render_short._gravar_caminho("s1", saiu, final=False)
    assert (await sincronia_do_short.obter_ajuste("s1"))["video_desatualizado"], "só a prévia saiu"
    await render_short._gravar_caminho("s1", saiu, final=True)
    assert not (await sincronia_do_short.obter_ajuste("s1"))["video_desatualizado"]


async def test_trocar_o_bruto_mantem_o_valor_e_pede_conferencia(fabrica):
    await fabrica.marcar()
    await sincronia_do_short.ajustar("s1", 200, "webcam")
    async with fabrica.b.sessoes() as db, db.begin():
        (await db.get_one(Corte, "c1")).arquivo_clip_path = "/storage/projetos/p1/outro.mkv"

    trocado = await sincronia_do_short.obter_ajuste("s1")
    assert (trocado["atraso_ms"], trocado["bruto_mudou"]) == (200, True)

    # Repetir o valor é ter conferido.
    assert not (await sincronia_do_short.ajustar("s1", 200, "webcam"))["bruto_mudou"]


@pytest.mark.parametrize(("ms", "alvo"), [(1501, "webcam"), (-1501, "imagem"), (100, "tela")])
async def test_o_que_nao_cabe_e_recusado(fabrica, ms, alvo):
    await fabrica.marcar()
    with pytest.raises(PedidoInvalido):
        await sincronia_do_short.ajustar("s1", ms, alvo)
    assert (await fabrica.short()).sincronia_ms is None


async def test_short_que_nao_existe(fabrica):
    with pytest.raises(NaoEncontrado):
        await sincronia_do_short.obter_ajuste("nenhum")


_DEGRAU = {"inicio_seg": 0, "fim_seg": 9999, "atraso_ms": -433, "conferido": True}


def _medida(*, conclusiva=True, inteira=0, versao=VERSAO, **outros):
    camada = {"conclusiva": conclusiva, "degraus": []}
    camada |= outros or {"atraso_da_live_ms": inteira}
    return json.dumps({"versao": versao, "camadas": {"webcam": camada}})


async def _gravar(fabrica, *, projeto=None, corte=None):
    async with fabrica.b.sessoes() as db, db.begin():
        for modelo, id_, campos in ((Projeto, "p1", projeto), (Corte, "c1", corte)):
            for nome, valor in (campos or {}).items():
                setattr(await db.get_one(modelo, id_), nome, valor)


async def _automatico(fabrica):
    return (await sincronia_do_short.obter_ajuste("s1"))["automatico"]


@pytest.mark.parametrize(
    ("medida", "situacao", "ms"),
    [
        (_medida(inteira=733), "corrige", 733),
        (_medida(inteira=200), "pouco", 200),
        (_medida(), "no_tempo", 0),
        (_medida(conclusiva=False), "sem_sinal", 0),
        (_medida(inteira=733, versao=VERSAO - 1), "sem_live", 0),
        ("{estragado", "sem_live", 0),
        # Gravada antes de o atraso da live inteira existir: calar não é estar no tempo.
        (_medida(atraso_normal_ms=733), "sem_live", 0),
        (_medida(atraso_normal_ms=733, degraus=[_DEGRAU]), "sem_live", 0),
    ],
)
async def test_a_tela_diz_o_que_o_automatico_faz(fabrica, medida, situacao, ms):
    await fabrica.marcar()
    await _gravar(fabrica, projeto={"sincronia_da_live": medida})
    lido = await _automatico(fabrica)
    assert (lido["situacao"], lido["atraso_ms"]) == (situacao, ms)
    pedaco = {"inicio_seg": 40.0, "fim_seg": 60.0, "atraso_ms": ms}
    assert lido["pedacos"] == ([pedaco] if situacao == "corrige" else [])


async def test_o_corte_acertado_de_ouvido_nao_e_corrigido_de_novo(fabrica):
    await fabrica.marcar()
    await _gravar(fabrica, projeto={"sincronia_da_live": _medida(inteira=733)})
    corte = await fabrica.b.corte()
    bruto = fabrica.b.projetos / "p1" / "cortes" / "c1" / Path(corte.arquivo_clip_path).name
    trechos_do_bruto.gravar(bruto, [(1000.0, 1100.0)], audio_offset_ms=-700)
    assert (await _automatico(fabrica))["situacao"] == "ajustado_no_corte"


async def test_bruto_sem_o_registro_dos_trechos(fabrica):
    await fabrica.marcar()
    await _gravar(fabrica, projeto={"sincronia_da_live": _medida(inteira=733)})
    corte = await fabrica.b.corte()
    pasta = fabrica.b.projetos / "p1" / "cortes" / "c1"
    trechos_do_bruto.arquivo_do_registro(pasta / Path(corte.arquivo_clip_path).name).unlink()
    assert (await _automatico(fabrica))["situacao"] == "bruto_sem_registro"


async def _com_a_live_em_disco(fabrica, monkeypatch, medir):
    live = fabrica.b.projetos / "p1" / "live.mp4"
    live.write_bytes(b"live")
    await fabrica.marcar()
    await _gravar(fabrica, projeto={"arquivo_video_path": "/storage/projetos/p1/live.mp4"})
    medidor = AsyncMock(side_effect=medir)
    monkeypatch.setattr(sincronia_do_short, "obter_medida_em_dia", medidor)
    return medidor


async def test_a_live_sem_medida_e_medida_ao_renderizar_com_andamento(fabrica, monkeypatch):
    fila = []

    async def medir(projeto_id, _video, *, ao_medir):
        ao_medir()
        fila.append(ShortsProgress.get("s1")["fila"])
        await _gravar(fabrica, projeto={"sincronia_da_live": _medida(inteira=733)})

    medidor = await _com_a_live_em_disco(fabrica, monkeypatch, medir)
    assert (await _automatico(fabrica))["situacao"] == "sem_medida"
    ShortsProgress.iniciar("s1", estagio="final")

    await sincronia_do_short.medir_a_live_se_preciso("s1")

    assert medidor.await_count == 1 and "Medindo a sincronia da live" in fila[0]
    assert (await _automatico(fabrica))["situacao"] == "corrige"


async def test_medicao_que_falha_nao_derruba_o_short_e_diz_o_motivo(fabrica, monkeypatch, tmp_path):
    await _com_a_live_em_disco(fabrica, monkeypatch, RuntimeError("sem memória"))
    await sincronia_do_short.medir_a_live_se_preciso("s1")
    contexto, comando = await _comando(fabrica, monkeypatch, tmp_path)
    assert comando.count("-i") == 1
    assert json.loads(contexto.imagem.registro)["situacao"] == "falhou"


async def test_quem_ajustou_a_mao_nao_espera_medicao(fabrica, monkeypatch):
    medidor = await _com_a_live_em_disco(fabrica, monkeypatch, None)
    await sincronia_do_short.ajustar("s1", 0, "webcam")
    await sincronia_do_short.medir_a_live_se_preciso("s1")
    medidor.assert_not_awaited()


async def test_levar_aos_outros_nao_passa_por_cima_de_quem_foi_acertado(fabrica):
    await fabrica.marcar()
    await fabrica.marcar((70, 90), short_id="s2")
    await fabrica.marcar((10, 20), short_id="s3", sincronia_ms=80)
    await fabrica.marcar((20, 30), short_id="s4", status="rejeitado")
    await fabrica.marcar((30, 38), short_id="s5", arquivo_short_path="s5.mp4")
    antes = await sincronia_do_short.ajustar("s1", 200, "imagem")
    assert antes["outros"] == {"mudam": 2, "renderizados": 1}

    assert await sincronia_do_short.levar_aos_outros("s1") == {"mudados": 2, "mantidos": 1}

    levado = await sincronia_do_short.obter_ajuste("s2")
    assert (levado["atraso_ms"], levado["alvo"], levado["bruto_mudou"]) == (200, "imagem", False)
    assert (await fabrica.short("s3")).sincronia_ms == 80
    assert (await fabrica.short("s4")).sincronia_ms is None

    # Refinou e levou de novo: muda quem recebeu, menos o que foi acertado depois.
    assert (await sincronia_do_short.obter_ajuste("s1"))["outros"]["mudam"] == 0
    await sincronia_do_short.ajustar("s5", 220, "imagem")
    await sincronia_do_short.ajustar("s1", 260, "imagem")
    assert await sincronia_do_short.levar_aos_outros("s1") == {"mudados": 1, "mantidos": 2}
    assert (await fabrica.short("s2")).sincronia_ms == 260
    assert (await fabrica.short("s5")).sincronia_ms == 220


async def test_so_pede_novo_render_o_video_que_sairia_diferente(fabrica):
    await fabrica.marcar()
    await fabrica.marcar((70, 90), short_id="s2", arquivo_short_path="s2.mp4")
    # O vídeo do s2 saiu como o bruto: "como está" não o muda, um ajuste sim.
    como_esta = await sincronia_do_short.ajustar("s1", 0, "webcam")
    assert como_esta["outros"] == {"mudam": 1, "renderizados": 0}
    ajustado = await sincronia_do_short.ajustar("s1", 200, "webcam")
    assert ajustado["outros"] == {"mudam": 1, "renderizados": 1}


async def test_a_tela_conhece_todo_motivo_do_automatico():
    aceitos = AutomaticoDoShort.model_json_schema()["properties"]["situacao"]["enum"]
    # `falhou` só existe no vídeo que saiu sem a medida.
    assert set(aceitos) == {s.value for s in Situacao} - {Situacao.FALHOU}


async def test_quem_nao_usa_a_medida_nao_espera_por_ela(fabrica, monkeypatch):
    medidor = await _com_a_live_em_disco(fabrica, monkeypatch, None)
    corte = await fabrica.b.corte()
    bruto = fabrica.b.projetos / "p1" / "cortes" / "c1" / Path(corte.arquivo_clip_path).name
    trechos_do_bruto.gravar(bruto, [(1000.0, 1100.0)], audio_offset_ms=-700)
    await sincronia_do_short.medir_a_live_se_preciso("s1")
    medidor.assert_not_awaited()


async def test_descartar_o_bruto_nao_envelhece_o_video_pronto(fabrica):
    await fabrica.renderizado()
    saiu = {"modo": "automatico", "alvo": "webcam", "situacao": "corrige", "atraso_ms": 733}
    saiu |= {"pedacos": [[40, 60, 733]], "conferencia": None}
    async with fabrica.b.sessoes() as db, db.begin():
        (await db.get_one(Short, "s1")).sincronia_do_video = json.dumps(saiu)
    await _gravar(fabrica, projeto={"sincronia_da_live": _medida(inteira=733)})
    assert not (await sincronia_do_short.obter_ajuste("s1"))["video_desatualizado"]

    await _gravar(fabrica, corte={"arquivo_clip_path": ""})

    lido = await sincronia_do_short.obter_ajuste("s1")
    assert lido["automatico"]["situacao"] == "sem_bruto"
    assert not lido["video_desatualizado"]


async def test_o_short_com_palco_tambem_sai_ajustado(fabrica, monkeypatch, tmp_path):
    await fabrica.marcar()
    await sincronia_do_short.ajustar("s1", 200, "webcam")
    contexto, _ = await _comando(fabrica, monkeypatch, tmp_path)
    regioes = {"pessoa": {"x": 0, "y": 0, "w": 480, "h": 270}}
    regioes["tela"] = {"x": 480, "y": 0, "w": 1440, "h": 810}
    plano = montar_plano(montar_modelo(de_chave("dividida_empilhada"), regioes), regioes)
    comando = render_short._comando_do_quadro(
        replace(contexto, plano=plano),
        tmp_path / "s.mp4",
        inicio_seg=40.0,
        duracao_seg=10.0,
        com_filtro=False,
    )
    assert [str(c) for c in comando].count(str(contexto.bruto)) == 2


@pytest.mark.parametrize("final", [True, False])
async def test_o_render_mede_antes_da_vaga_e_confere_depois(fabrica, monkeypatch, final):
    await fabrica.marcar()
    passos = []

    @asynccontextmanager
    async def vaga(_avisar):
        passos.append("vaga")
        yield

    async def medir(short_id):
        passos.append(f"mede {short_id}")

    async def renderizar(_short_id):
        passos.append("render")

    monkeypatch.setattr(render_short, "vaga_de_render", vaga)
    monkeypatch.setattr(render_short, "medir_a_live_se_preciso", medir)
    for nome in ("renderizar_short", "renderizar_previa"):
        monkeypatch.setattr(render_short, nome, renderizar)
    monkeypatch.setattr(render_short.conferencia_da_legenda, "pedir", lambda _ids: None)
    monkeypatch.setattr(
        render_short, "conferir_a_sincronia", lambda i: passos.append(f"confere {i}")
    )
    ShortsProgress.iniciar("s1", estagio="final")

    await render_short._renderizar_em_background("s1", final=final)

    assert passos == ["mede s1", "vaga", "render", *(["confere s1"] if final else [])]
