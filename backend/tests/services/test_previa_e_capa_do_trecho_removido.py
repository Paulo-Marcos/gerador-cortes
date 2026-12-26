"""A prévia e a capa que ainda mostram um trecho que saiu (RN-73).

As duas são arquivos guardados, e a troca do bruto não os refaz. A tela avisa, sem apagar
nem bloquear, e só quando o que se vê saiu mesmo: a troca que manteve o trecho não avisa.
"""

import json
from pathlib import Path

import pytest
import pytest_asyncio
from app.domain.compartilhado.tempo_da_live import instante_na_live
from app.domain.short.janela_na_live import mostra
from app.models import MetadadoShort, Short
from app.services import capa_short, shorts_prontos
from app.services.render import render_short
from app.services.shorts_do_bruto import gravar_a_capa, gravar_o_que_mostra

from tests.services.test_layout_segue_o_trecho import bancada  # noqa: F401 — fixture
from tests.services.test_short_depois_da_troca import _perder_o_registro, _trocar
from tests.services.test_short_segue_o_trecho import fabrica  # noqa: F401 — fixture


class Arquivos:
    """Grava prévia, vídeo e capa como o render e a tela da capa gravam."""

    def __init__(self, fabrica, monkeypatch):  # noqa: F811
        self.f = fabrica
        for modulo in (capa_short, render_short, shorts_prontos):
            monkeypatch.setattr(modulo, "AsyncSessionLocal", fabrica.b.sessoes)

        async def _frame(_video, destino, _instante):
            Path(destino).write_bytes(b"quadro")

        monkeypatch.setattr(capa_short, "_extrair_frame", _frame)

    async def render(self, *cortes, final: bool) -> None:
        nome = "short.mp4" if final else "previa.mp4"
        relativo = f"/storage/projetos/p1/{nome}"
        (self.f.b.projetos / "p1" / nome).write_bytes(b"video")
        pronto = render_short.ResultadoRender(Path(nome), relativo, "", 0, cortes=cortes)
        await render_short._gravar_caminho("s1", pronto, final=final)

    async def capa(self, instante: float) -> None:
        await capa_short.gerar("s1", instante)

    async def aviso(self) -> set[str]:
        lido = (await self.f.lido())["aviso_do_trecho"] or {}
        return {chave for chave, vale in lido.items() if vale}


@pytest.fixture
def arquivos(fabrica, monkeypatch):  # noqa: F811
    return Arquivos(fabrica, monkeypatch)


# ─── A prévia ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_previa_com_trecho_removido_avisa_ate_ser_refeita(fabrica, arquivos):  # noqa: F811
    await fabrica.b.gerar_bruto()
    await fabrica.marcar(status="aprovado")
    await arquivos.render((40, 60), final=False)
    await _trocar(fabrica.b, (1010, 1020))
    assert await arquivos.aviso() == set(), "o trecho da prévia segue no corte"
    await _trocar(fabrica.b, (1010, 1020), (1045, 1050))
    assert await arquivos.aviso() == {"previa_tem_removido"}
    assert (await fabrica.short()).arquivo_previa_path, "avisa, não apaga"
    await arquivos.render((30, 45), final=False)
    assert await arquivos.aviso() == set()


@pytest.mark.asyncio
async def test_a_previa_nao_avisa_depois_do_video_pronto(fabrica, arquivos):  # noqa: F811
    """O cartão do short renderizado mostra o vídeo, e não a prévia."""
    await fabrica.b.gerar_bruto()
    await fabrica.marcar(status="aprovado")
    await arquivos.render((40, 60), final=False)
    await _trocar(fabrica.b, (1045, 1050))
    await arquivos.render((40, 55), final=True)
    assert await arquivos.aviso() == set()


@pytest.mark.asyncio
async def test_a_previa_de_antes_desta_versao(fabrica):  # noqa: F811
    await fabrica.b.gerar_bruto()
    await fabrica.marcar(status="aprovado", arquivo_previa_path="/storage/projetos/p1/p.mp4")
    await _trocar(fabrica.b, (1045, 1050))
    assert (await fabrica.lido())["aviso_do_trecho"]["previa_tem_removido"] is True


# ─── A capa ──────────────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def com_capa(fabrica, arquivos):  # noqa: F811
    """Vídeo pronto de 1040–1060 da live."""
    await fabrica.b.gerar_bruto()
    await fabrica.marcar()
    await arquivos.render((40, 60), final=True)
    return arquivos


@pytest.mark.asyncio
@pytest.mark.parametrize(("instante", "avisa"), [(7.0, True), (2.0, False), (15.0, False)])
async def test_a_capa_so_avisa_se_o_quadro_saiu_do_video(fabrica, com_capa, instante, avisa):  # noqa: F811
    """7 s é a live 1047, que saiu; 2 s e 15 s são 1042 e 1055, que ficaram."""
    await com_capa.capa(instante)
    await _trocar(fabrica.b, (1010, 1020), (1045, 1050))
    await com_capa.render((30, 45), final=True)
    assert await com_capa.aviso() == ({"capa_fora_do_video"} if avisa else set())
    no_lote = json.dumps(await shorts_prontos.listar_prontos(), default=str)
    assert ('"capa_fora_do_video": true' in no_lote) is avisa


@pytest.mark.asyncio
async def test_antes_do_render_novo_quem_avisa_e_o_video(fabrica, com_capa):  # noqa: F811
    await com_capa.capa(7.0)
    await _trocar(fabrica.b, (1045, 1050))
    assert await com_capa.aviso() == {"video_tem_removido"}


@pytest.mark.asyncio
async def test_capa_nova_ou_desenhada_tira_o_aviso(fabrica, com_capa):  # noqa: F811
    for trocar_a_capa in (
        lambda: com_capa.capa(1.0),
        lambda: capa_short.subir_arte("s1", b"arte", "arte.png"),
    ):
        await fabrica.b.remover_trecho()
        await fabrica.b.gerar_bruto()
        await com_capa.render((40, 60), final=True)
        await com_capa.capa(7.0)
        await _trocar(fabrica.b, (1045, 1050))
        await com_capa.render((40, 55), final=True)
        assert await com_capa.aviso() == {"capa_fora_do_video"}
        await trocar_a_capa()
        assert await com_capa.aviso() == set()


@pytest.mark.asyncio
async def test_a_capa_de_antes_desta_versao(fabrica, com_capa):  # noqa: F811
    """O quadro gravado sem âncora é situado no vídeo de que saiu, antes de ele ser trocado."""
    async with fabrica.b.sessoes() as db:
        capa = {"capa_path": "p1/capa.jpg", "capa_instante_seg": 7.0}
        db.add(MetadadoShort(id="m1", short_id="s1", **capa))
        await db.commit()
    await _trocar(fabrica.b, (1045, 1050))
    await com_capa.render((40, 55), final=True)
    assert await com_capa.aviso() == {"capa_fora_do_video"}


@pytest.mark.asyncio
@pytest.mark.parametrize("capa_nova", [False, True])
async def test_a_capa_do_video_antigo_sobrevive_a_um_render_igual(fabrica, arquivos, capa_nova):  # noqa: F811
    """O vídeo não tem anotação, mas a janela e o registro do bruto dizem o que ele mostra."""
    await fabrica.b.gerar_bruto()
    (fabrica.b.projetos / "p1" / "short.mp4").write_bytes(b"video")
    await fabrica.marcar(status="renderizado", arquivo_short_path="/storage/projetos/p1/short.mp4")
    if capa_nova:
        await arquivos.capa(7.0)
    else:
        async with fabrica.b.sessoes() as db:
            capa = {"capa_path": "p1/capa.jpg", "capa_instante_seg": 7.0}
            db.add(MetadadoShort(id="m1", short_id="s1", **capa))
            await db.commit()
    await arquivos.render((40, 60), final=True)
    await _trocar(fabrica.b, (1045, 1050))
    await arquivos.render((40, 55), final=True)
    assert await arquivos.aviso() == {"capa_fora_do_video"}


@pytest.mark.asyncio
async def test_a_arte_de_antes_desta_versao_nao_avisa(fabrica, com_capa):  # noqa: F811
    async with fabrica.b.sessoes() as db:
        db.add(MetadadoShort(id="m1", short_id="s1", capa_path="p1/capa_arte.png"))
        await db.commit()
    await _trocar(fabrica.b, (1035, 1050))
    await com_capa.render((35, 45), final=True)
    assert await com_capa.aviso() == set()


@pytest.mark.asyncio
async def test_escolher_a_capa_nao_e_editar_o_short(fabrica, com_capa):  # noqa: F811
    antes = (await fabrica.short()).atualizado_em
    await com_capa.capa(7.0)
    assert (await fabrica.short()).atualizado_em == antes


@pytest.mark.asyncio
async def test_a_previa_refeita_vale_pelo_que_mostra_agora(fabrica, arquivos):  # noqa: F811
    """A nova começa em 1050: tirar 1045–1050 não a atinge, e remarcar a janela também não."""
    await fabrica.b.gerar_bruto()
    await fabrica.marcar(status="aprovado")
    await arquivos.render((40, 60), final=False)
    await arquivos.render((50, 60), final=False)
    await fabrica.editar(inicio_seg=42.0)
    await _trocar(fabrica.b, (1045, 1050))
    assert await arquivos.aviso() == set()


@pytest.mark.asyncio
async def test_a_previa_antiga_de_janela_duvidosa_nao_inventa_aviso(fabrica):  # noqa: F811
    """Do bruto sem registro não se sabe o que a prévia mostra; o short já pede para conferir."""
    await fabrica.marcar(status="aprovado", arquivo_previa_path="/storage/projetos/p1/p.mp4")
    await _perder_o_registro(fabrica.b)
    await _trocar(fabrica.b, (1010, 1020))
    await _trocar(fabrica.b, (1010, 1020), (1055, 1060))
    aviso = (await fabrica.lido())["aviso_do_trecho"]
    assert (aviso["sem_registro"], aviso["previa_tem_removido"]) == (True, False)


@pytest.mark.asyncio
async def test_o_aviso_da_capa_resiste_a_outro_render(fabrica, com_capa):  # noqa: F811
    await com_capa.capa(7.0)
    await _trocar(fabrica.b, (1045, 1050))
    for _ in range(2):
        await com_capa.render((40, 55), final=True)
        assert await com_capa.aviso() == {"capa_fora_do_video"}


@pytest.mark.asyncio
async def test_sem_saber_o_que_o_video_mostra_a_capa_nao_avisa(fabrica, com_capa):  # noqa: F811
    await com_capa.capa(7.0)
    await com_capa.render(final=True)
    assert await com_capa.aviso() == set()


@pytest.mark.asyncio
async def test_a_previa_de_bruto_sem_registro_nao_inventa_aviso_ao_remarcar(fabrica, arquivos):  # noqa: F811
    """Remarcar confere a janela, e não a prévia: ela segue sem se saber o que mostra."""
    await fabrica.marcar(status="aprovado")
    await _perder_o_registro(fabrica.b)
    await arquivos.render((40, 60), final=False)
    await _trocar(fabrica.b)
    await fabrica.editar(inicio_seg=70.0, fim_seg=90.0)
    await _trocar(fabrica.b, (1075, 1080))
    assert await arquivos.aviso() == set()
    await arquivos.render((70, 85), final=False)
    await _trocar(fabrica.b, (1075, 1080), (1085, 1088))
    assert await arquivos.aviso() == {"previa_tem_removido"}, "refeita, volta a se saber"


@pytest.mark.asyncio
async def test_a_previa_de_antes_com_a_janela_em_duvida(fabrica):  # noqa: F811
    """A versão anterior guardou a dúvida da janela, mas nada sobre a prévia."""
    await fabrica.b.gerar_bruto()
    previa = {"arquivo_previa_path": "/storage/projetos/p1/p.mp4"}
    await fabrica.marcar(status="aprovado", na_live='{"sem_registro": true}', **previa)
    await _trocar(fabrica.b, (1045, 1050))
    assert (await fabrica.lido())["aviso_do_trecho"]["previa_tem_removido"] is False


@pytest.mark.asyncio
async def test_a_capa_de_um_video_desconhecido_nao_e_situada_no_seguinte(fabrica, arquivos):  # noqa: F811
    await fabrica.marcar()
    await _perder_o_registro(fabrica.b)
    await arquivos.render((40, 60), final=True)
    await arquivos.capa(12.0)  # a live 1052, que nenhuma troca tira
    await _trocar(fabrica.b)
    await fabrica.editar(inicio_seg=30.0)
    await arquivos.render((30, 60), final=True)
    await _trocar(fabrica.b, (1040, 1045))
    await arquivos.render((30, 55), final=True)
    assert await arquivos.aviso() == set()
    await arquivos.capa(12.0)  # agora 1047: a capa nova volta a ser situada
    await _trocar(fabrica.b, (1040, 1050))
    await arquivos.render((30, 50), final=True)
    assert await arquivos.aviso() == {"capa_fora_do_video"}


@pytest.mark.asyncio
async def test_a_previa_refeita_sem_se_saber_a_fala_perde_a_anotacao(fabrica, arquivos):  # noqa: F811
    await fabrica.b.gerar_bruto()
    await fabrica.marcar(status="aprovado")
    await arquivos.render((40, 60), final=False)
    await arquivos.render(final=False)
    await _trocar(fabrica.b, (1045, 1050))
    assert await arquivos.aviso() == set()


@pytest.mark.asyncio
async def test_a_arte_enviada_no_fim_do_render_nao_se_perde(fabrica, com_capa):  # noqa: F811
    await com_capa.capa(7.0)
    async with fabrica.b.sessoes() as db:
        lido_antes = await db.get(Short, "s1")
        await capa_short.subir_arte("s1", b"arte", "arte.png")
        await gravar_o_que_mostra(db, lido_antes, [(50.0, 60.0)], final=True)
        await db.commit()
    assert await com_capa.aviso() == set()


@pytest.mark.asyncio
async def test_o_render_que_termina_enquanto_se_troca_a_capa_nao_se_perde(fabrica, com_capa):  # noqa: F811
    async with fabrica.b.sessoes() as db:
        lido_antes = await db.get(Short, "s1")
        await com_capa.render((50, 60), final=True)
        await gravar_a_capa(db, lido_antes.id, 1042.0)
        await db.commit()
    assert await com_capa.aviso() == {"capa_fora_do_video"}


def test_as_bordas():
    assert mostra([(40.0, 60.0)], 60.0) and mostra([(40.0, 60.0)], 39.9)
    assert not mostra([(40.0, 60.0)], 61.0)
    video = [(100.0, 110.0), (120.0, 140.0)]
    assert [instante_na_live(s, video) for s in (0, 10, 30, 99)] == [100.0, 120.0, 140.0, 140.0]
    assert instante_na_live(5, []) is None
