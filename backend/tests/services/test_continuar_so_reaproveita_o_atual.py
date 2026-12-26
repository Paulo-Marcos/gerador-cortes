"""O "continuar" do render só reaproveita o que ainda é o do corte (RN-76).

Regerar o bruto e pedir "Continuar de onde parou" entregava o vídeo com o conteúdo antigo
e dizia sucesso: a grade e o final eram pulados por existirem e abrirem, sem ninguém
perguntar de qual bruto, layout ou cena eles saíram.

A troca do bruto, o pipeline e o banco são os de verdade. Só FFmpeg e Remotion são
trocados, por dublês que gravam no arquivo o que receberam: "o que o vídeo mostra" se lê
no próprio `video.mp4`.
"""

import json
import os
from pathlib import Path
from unittest.mock import AsyncMock

import app.services.render.pipeline_render as pr
import pytest
import pytest_asyncio
from app.models import Corte, Projeto
from app.routers import export as export_router
from app.services import validacao_publicacao
from app.services.render import origem_dos_artefatos
from app.services.render.origem_dos_artefatos import final_ficou_para_tras

from tests.services.test_layout_segue_o_trecho import bancada, comp

__all__ = ["bancada"]

AUTO = {"start_from": "auto", "continuar": True}
SO_GRADE = {"start_from": "grade", "parar_em": "grade", "continuar": True}
SO_FINAL = {"start_from": "render_final", "continuar": True}
# Longe uma da outra: cada cena vira um overlay próprio.
CENAS = [
    {"id": "a", "tipo": "destaque", "inicio": 5.0, "fim": 10.0, "titulo": "Primeira"},
    {"id": "b", "tipo": "destaque", "inicio": 60.0, "fim": 65.0, "titulo": "Segunda"},
]


class Ilha:
    """O render de um corte, com a conta do que rodou."""

    def __init__(self, bancada):
        self.b = bancada
        self.pasta = bancada.projetos / "p1" / "cortes" / "c1"
        self.final = self.pasta / "upload_ready" / "video.mp4"
        self.grade = self.pasta / "graded" / "clip_graded.mp4"
        self.rodou: list[str] = []
        self.falhar_no: str | None = None
        self.durante_a_grade = None

    async def gravar(self, modelo=Corte, chave="c1", **campos) -> None:
        async with self.b.sessoes() as db:
            linha = await db.get(modelo, chave)
            for campo, valor in campos.items():
                setattr(linha, campo, valor)
            await db.commit()

    async def cenas(self, *cenas) -> None:
        await self.gravar(cenas_remotion=json.dumps({"cenas": list(cenas)}), cenas_validadas=1)

    async def layout(self, **layout) -> None:
        """Muda o layout; o gesto desfaz a validação do plano (RN-38), que o operador refaz."""
        await self.b.editar(layout_youtube=layout)
        await self.gravar(cenas_validadas=1)

    async def render(self, filtro="filtro_a", **opcoes) -> dict:
        self.rodou = []
        return await pr.renderizar_pipeline_otimizado("c1", filtro=filtro, **opcoes)

    async def bruto_atual(self) -> str:
        return Path((await self.b.corte()).arquivo_clip_path).name

    def no_video(self) -> dict:
        return json.loads(self.final.read_text())

    def titulos_no_video(self) -> list[str]:
        return [cena["titulo"] for ov in self.no_video()["overlays"] for cena in ov["cenas"]]


@pytest.fixture
def ilha(bancada, monkeypatch):
    ilha = Ilha(bancada)

    async def _valido(arquivo):
        return arquivo.exists()

    async def _bundle(_pasta):
        return bancada.projetos

    async def _finalizar(*_a, **_k):
        return None

    async def _grade(bruto, saida, filtro, *, layout_youtube, **_k):
        ilha.rodou.append("grade")
        saida.write_text(json.dumps({"bruto": bruto.name, "filtro": filtro, "l": layout_youtube}))
        if ilha.durante_a_grade:
            await ilha.durante_a_grade()
        if ilha.falhar_no == "grade":
            raise RuntimeError("o app fechou")

    async def _overlay(chunk, saida, *_a, **_k):
        if ilha.falhar_no == chunk["id"]:
            raise RuntimeError("o app fechou")
        ilha.rodou.append(chunk["id"])
        cenas = pr._construir_cenas_chunk_relativas(chunk["start_sec"], chunk["entries"])
        saida.write_text(json.dumps({"cenas": cenas}) + " " * 300_000)

    async def _final(grade, chunks, pasta, saida, **_k):
        ilha.rodou.append("final")
        arquivos, tempos = pr._resolver_overlays_para_composicao(chunks, pasta)
        overlays = [
            {**json.loads(a.read_text()), "inicio": t["start_sec"]}
            for a, t in zip(arquivos, tempos, strict=True)
        ]
        saida.write_text(json.dumps({"grade": json.loads(grade.read_text()), "overlays": overlays}))

    monkeypatch.setattr(pr, "AsyncSessionLocal", bancada.sessoes)
    monkeypatch.setattr(pr, "projetos_dir", lambda: bancada.projetos)
    monkeypatch.setattr(origem_dos_artefatos, "projetos_dir", lambda: bancada.projetos)
    monkeypatch.setattr(pr, "_validar_video_completo", _valido)
    monkeypatch.setattr(pr, "_preparar_bundle_overlay", _bundle)
    monkeypatch.setattr(pr, "_executar_grade", _grade)
    monkeypatch.setattr(pr, "_executar_render_overlay_chunk", _overlay)
    monkeypatch.setattr(pr, "_executar_render_final", _final)
    monkeypatch.setattr(pr, "_finalizar_corte", _finalizar)
    return ilha


@pytest_asyncio.fixture
async def pronta(ilha):
    """Um corte já renderizado por inteiro."""
    await ilha.b.gerar_bruto()
    await ilha.cenas(*CENAS)
    await ilha.render(start_from="grade", continuar=False)
    assert sorted(ilha.rodou) == ["001", "002", "final", "grade"]
    return ilha


async def _trocar_o_bruto(ilha) -> str:
    await ilha.b.remover_trecho((1020, 1040))
    await ilha.b.gerar_bruto()
    await ilha.gravar(cenas_validadas=1)
    return await ilha.bruto_atual()


# ─── O defeito: vídeo novo com conteúdo velho ────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("pedido", [AUTO, SO_FINAL], ids=["continuar", "so_o_final"])
async def test_bruto_regerado_nao_sai_com_o_video_antigo(pronta, pedido):
    novo = await _trocar_o_bruto(pronta)
    await pronta.render(**pedido)
    assert pronta.no_video()["grade"]["bruto"] == novo


@pytest.mark.asyncio
@pytest.mark.parametrize("pedido", [AUTO, SO_FINAL], ids=["continuar", "so_o_final"])
async def test_grade_adiantada_antes_da_troca_do_bruto_nao_entra(ilha, pedido):
    """O caso que a data do arquivo não pega: o final nasce depois do bruto novo."""
    await ilha.b.gerar_bruto()
    await ilha.cenas()
    await ilha.render(**SO_GRADE)
    novo = await _trocar_o_bruto(ilha)
    await ilha.render(**pedido)
    assert ilha.no_video()["grade"]["bruto"] == novo


@pytest.mark.asyncio
async def test_layout_mudado_depois_da_grade_chega_ao_video(pronta):
    await pronta.layout(regioes=[comp(10, 20)])
    await pronta.render(**AUTO)
    assert pronta.no_video()["grade"]["l"]["regioes"][0]["inicio"] == 10
    assert pronta.rodou == ["grade", "final"], "os overlays não mudaram"


@pytest.mark.asyncio
async def test_bruto_novo_de_mesma_duracao_tambem_refaz(pronta):
    """O de uma correção de sincronia: mesmos trechos, mesma duração, outro arquivo."""
    antigo = await pronta.bruto_atual()
    await pronta.b.gerar_bruto()
    await pronta.render(**AUTO)
    assert pronta.rodou == ["grade", "final"]
    assert pronta.no_video()["grade"]["bruto"] == await pronta.bruto_atual() != antigo


@pytest.mark.asyncio
@pytest.mark.parametrize("com_palco", [True, False])
@pytest.mark.parametrize("mudou", ["nome", "imagem"])
async def test_cabecalho_do_canal_so_refaz_o_corte_que_mostra_o_palco(
    pronta, monkeypatch, tmp_path, com_palco, mudou
):
    componentes = origem_dos_artefatos.palco_componentes
    imagem = tmp_path / "cabecalho.png"
    imagem.write_bytes(b"antes")
    monkeypatch.setattr(componentes, "imagem_para_servir", lambda _c: imagem)
    if com_palco:
        await pronta.layout(regioes=[comp(10, 20)])
        await pronta.render(**AUTO)
    if mudou == "nome":
        novo = {"cabecalho": {"nome": "Outro nome"}}
        monkeypatch.setattr(componentes, "props_para_palco", lambda: novo)
    else:
        imagem.write_bytes(b"depois")
    await pronta.render(**AUTO)
    assert pronta.rodou == (["grade", "final"] if com_palco else [])


@pytest.mark.asyncio
@pytest.mark.parametrize("gesto", ["mover", "apagar"])
async def test_video_aberto_num_player_na_troca_e_refeito_depois(pronta, monkeypatch, gesto):
    movida = {**CENAS[1], "inicio": 70.0, "fim": 75.0}
    await pronta.cenas(CENAS[0], *([movida] if gesto == "mover" else []))
    publicar = pr._publicar_video_final

    async def _preso(*_a):
        raise PermissionError("feche players")

    monkeypatch.setattr(pr, "_publicar_video_final", _preso)
    with pytest.raises(PermissionError):
        await pronta.render(**AUTO)
    assert not final_ficou_para_tras(await pronta.b.corte()), "o bruto não mudou"

    monkeypatch.setattr(pr, "_publicar_video_final", publicar)
    await pronta.render(**AUTO)
    assert pronta.rodou == ["final"]
    inicios = [overlay["inicio"] for overlay in pronta.no_video()["overlays"]]
    assert len(inicios) == (2 if gesto == "mover" else 1)
    assert gesto == "apagar" or inicios[1] > 65


@pytest.mark.asyncio
async def test_padrao_do_projeto_que_o_corte_herda_refaz_a_grade(pronta):
    await pronta.gravar(Projeto, "p1", layout_youtube_padrao=json.dumps({"fundo": "cosmograph"}))
    await pronta.render(**AUTO)
    assert "grade" in pronta.rodou and "final" in pronta.rodou


@pytest.mark.asyncio
async def test_filtro_trocado_refaz_a_grade(pronta):
    await pronta.render(filtro="filtro_b", **AUTO)
    assert pronta.no_video()["grade"]["filtro"] == "filtro_b"


@pytest.mark.asyncio
@pytest.mark.parametrize("pedido", [AUTO, SO_FINAL], ids=["continuar", "so_o_final"])
async def test_cena_editada_refaz_so_o_overlay_dela(pronta, pedido):
    await pronta.cenas(CENAS[0], {**CENAS[1], "titulo": "Corrigida"})
    await pronta.render(**pedido)
    assert pronta.titulos_no_video() == ["Primeira", "Corrigida"]
    assert pronta.rodou == ["002", "final"]


@pytest.mark.asyncio
async def test_cena_so_deslocada_reaproveita_o_overlay_e_muda_o_final(pronta):
    await pronta.cenas(CENAS[0], {**CENAS[1], "inicio": 70.0, "fim": 75.0})
    await pronta.render(**AUTO)
    assert pronta.rodou == ["final"]
    assert pronta.no_video()["overlays"][1]["inicio"] == pytest.approx(70.0)


@pytest.mark.asyncio
async def test_cena_apagada_sai_do_video(pronta):
    await pronta.cenas(CENAS[1])
    await pronta.render(**AUTO)
    assert pronta.titulos_no_video() == ["Segunda"]


@pytest.mark.asyncio
async def test_overlay_antigo_preso_num_player_para_o_render(pronta, monkeypatch):
    """Seguir comporia o card antigo; a frase diz o que fechar."""
    await pronta.cenas({**CENAS[0], "titulo": "Outra"}, CENAS[1])
    apagar = Path.unlink

    def _preso(arquivo, *a, **k):
        if arquivo.name.startswith("chunk_001") and arquivo.suffix in {".mov", ".webm"}:
            raise PermissionError("em uso")
        return apagar(arquivo, *a, **k)

    monkeypatch.setattr(Path, "unlink", _preso)
    with pytest.raises(RuntimeError, match="aberto em outro programa"):
        await pronta.render(**AUTO)


# ─── Continuar segue sendo continuar ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_sem_mudanca_nada_e_refeito(pronta):
    await pronta.render(**AUTO)
    assert pronta.rodou == []


@pytest.mark.asyncio
async def test_mudanca_que_o_corte_nao_herda_nao_refaz(pronta):
    """O corte decide o fundo; o padrão do projeto, mudando, não muda este vídeo."""
    await pronta.layout(fundo="cosmograph")
    await pronta.render(**AUTO)
    await pronta.gravar(Projeto, "p1", layout_youtube_padrao=json.dumps({"fundo": "topographic"}))
    await pronta.render(**AUTO)
    assert pronta.rodou == []


@pytest.mark.asyncio
async def test_app_fechado_no_meio_dos_overlays_so_faz_o_que_falta(ilha):
    await ilha.b.gerar_bruto()
    await ilha.cenas(*CENAS)
    ilha.falhar_no = "002"
    with pytest.raises(RuntimeError):
        await ilha.render(start_from="grade", continuar=False)
    ilha.falhar_no = None
    await ilha.render(**AUTO)
    assert "001" not in ilha.rodou and "grade" not in ilha.rodou
    assert ilha.titulos_no_video() == ["Primeira", "Segunda"]


@pytest.mark.asyncio
async def test_grade_que_o_worker_terminou_com_o_app_fechado(ilha):
    """O worker acaba o arquivo sozinho: sem mudança, serve; com outro layout, não."""
    await ilha.b.gerar_bruto()
    await ilha.cenas()
    ilha.falhar_no = "grade"
    with pytest.raises(RuntimeError):
        await ilha.render(**SO_GRADE)
    ilha.falhar_no = None
    await ilha.render(**{**AUTO, "parar_em": "grade"})
    assert ilha.rodou == []
    await ilha.layout(regioes=[comp(10, 20)])
    await ilha.render(**{**AUTO, "parar_em": "grade"})
    assert ilha.rodou == ["grade"]


@pytest.mark.asyncio
async def test_so_os_overlays_nao_refaz_a_grade_antiga(pronta):
    await pronta.layout(regioes=[comp(10, 20)])
    await pronta.render(start_from="overlays", parar_em="overlays", continuar=True)
    assert "grade" not in pronta.rodou


@pytest.mark.asyncio
async def test_so_o_final_sai_sem_o_overlay_que_falta_e_o_continuar_completa(pronta):
    (pronta.pasta / "overlays" / "chunk_002.mov").unlink(missing_ok=True)
    (pronta.pasta / "overlays" / "chunk_002.webm").unlink(missing_ok=True)
    await pronta.render(**SO_FINAL)
    assert pronta.titulos_no_video() == ["Primeira"]
    await pronta.render(**AUTO)
    assert pronta.titulos_no_video() == ["Primeira", "Segunda"]


# ─── Renders de antes do registro ────────────────────────────────────────────


def _esquecer_os_registros(ilha) -> None:
    for registro in ilha.pasta.rglob("*.origem.json"):
        registro.unlink()


@pytest.mark.asyncio
async def test_render_antigo_sem_registro_e_sem_mudanca_e_reaproveitado(pronta):
    _esquecer_os_registros(pronta)
    await pronta.render(**AUTO)
    assert pronta.rodou == []
    await pronta.layout(regioes=[comp(10, 20)])
    await pronta.render(**AUTO)
    assert pronta.rodou == ["grade", "final"], "a partir daqui a mudança é percebida"


@pytest.mark.asyncio
async def test_render_antigo_sem_registro_e_bruto_novo_e_refeito(pronta):
    _esquecer_os_registros(pronta)
    novo = await _trocar_o_bruto(pronta)
    agora = os.path.getmtime(pronta.pasta / novo)
    for artefato in (pronta.grade, *(pronta.pasta / "overlays").glob("chunk_*")):
        os.utime(artefato, (agora - 60, agora - 60))
    await pronta.render(**AUTO)
    assert pronta.no_video()["grade"]["bruto"] == novo
    assert {"001", "002"} <= set(pronta.rodou)


# ─── O vídeo pronto que ficou para trás avisa, sem bloquear ──────────────────


@pytest.mark.asyncio
async def test_final_de_bruto_antigo_e_reconhecido(pronta):
    assert not final_ficou_para_tras(await pronta.b.corte())
    await _trocar_o_bruto(pronta)
    assert final_ficou_para_tras(await pronta.b.corte())
    await pronta.render(**AUTO)
    assert not final_ficou_para_tras(await pronta.b.corte())


@pytest.mark.asyncio
async def test_final_antigo_sem_registro_e_reconhecido_pela_grade(pronta):
    """Final mais novo que o bruto, composto com a grade de antes dele."""
    _esquecer_os_registros(pronta)
    novo = pronta.pasta / await _trocar_o_bruto(pronta)
    bruto = os.path.getmtime(novo)
    os.utime(pronta.grade, (bruto - 60, bruto - 60))
    os.utime(pronta.final, (bruto + 60, bruto + 60))
    assert final_ficou_para_tras(await pronta.b.corte())


@pytest.mark.asyncio
async def test_bruto_regerado_durante_o_render_nao_passa_por_atual(ilha):
    await ilha.b.gerar_bruto()
    await ilha.cenas(*CENAS)
    antigo = await ilha.bruto_atual()

    async def _regerar():
        ilha.durante_a_grade = None
        await _trocar_o_bruto(ilha)

    ilha.durante_a_grade = _regerar
    await ilha.render(start_from="grade", continuar=False)
    assert ilha.no_video()["grade"]["bruto"] == antigo
    assert final_ficou_para_tras(await ilha.b.corte())
    await ilha.render(**AUTO)
    assert ilha.no_video()["grade"]["bruto"] == await ilha.bruto_atual()


@pytest.mark.asyncio
async def test_sem_video_ou_sem_bruto_nao_ha_o_que_avisar(ilha):
    assert not final_ficou_para_tras(await ilha.b.corte())
    await ilha.b.gerar_bruto()
    assert not final_ficou_para_tras(await ilha.b.corte())


@pytest.mark.asyncio
async def test_a_tela_e_a_publicacao_avisam_do_final_antigo(pronta, monkeypatch):
    for modulo in (export_router, validacao_publicacao):
        monkeypatch.setattr(modulo, "projetos_dir", lambda: pronta.b.projetos)
    monkeypatch.setattr(validacao_publicacao, "AsyncSessionLocal", pronta.b.sessoes)
    monkeypatch.setattr(validacao_publicacao, "probe_duracao", AsyncMock(return_value=100.0))

    async def _o_que_dizem():
        async with pronta.b.sessoes() as db:
            do_corte = await export_router.status_corte("c1", db)
            (da_live,) = (await export_router.status_export("p1", db))["cortes"]
        relatorio = await validacao_publicacao.ValidacaoPublicacaoService.validar("c1")
        rotulo = "Vídeo final do bruto atual"
        assert rotulo not in relatorio["pendencias"], "avisa, não bloqueia"
        return do_corte["final_defasado"], da_live["final_defasado"], rotulo in relatorio["avisos"]

    await pronta.gravar(status="processado")
    assert await _o_que_dizem() == (False, False, False)
    await _trocar_o_bruto(pronta)
    assert await _o_que_dizem() == (True, True, True)
