"""O que sobe ao YouTube: capítulos conferidos pelo arquivo, ou nenhum (RN-74)."""

import json
from unittest.mock import AsyncMock

import pytest
from app.domain.corte.capitulos import capitulos_da_descricao, sem_capitulos
from app.models import MetadadoCorte
from app.routers import export as export_router
from app.services import descricao_do_envio, validacao_publicacao
from sqlalchemy import select

from tests.services.test_capitulos_pontuais import (
    _BOA,
    _POR_PONTO,
    _com_descricao,
    _gerar,
    _lugares,
    _texto,
    bancada,
    corte,
    ia,
)
from tests.services.test_capitulos_seguem_o_video import (
    _avisos_na_tela,
    _checagem,
    _descricao,
    _editar,
    _final_feito_de,
    _linhas,
    _o_que_sobe,
)

__all__ = ["bancada", "corte", "ia"]

_INTEIRO = [(1000.0, 1100.0)]
_SEM_LISTA = "Corpo com  dois espaços. Debate às 20:00.\r\n\r\nP.S. do operador  "


@pytest.fixture(autouse=True)
def _aqui(corte, monkeypatch):  # noqa: F811
    monkeypatch.setattr(descricao_do_envio, "AsyncSessionLocal", corte.sessoes)
    # A duração que o ffprobe daria; `_o_que_sobe` a põe em 100 s, que é a do corte inteiro.
    validacao_publicacao._medidas.clear()


def _medida(monkeypatch, segundos):
    monkeypatch.setattr(validacao_publicacao, "probe_duracao", AsyncMock(return_value=segundos))


@pytest.mark.parametrize(
    ("texto", "sem"),
    [
        ("Corpo\n\nCapítulos:\n00:00 A\n00:30 B\n\n#tag", "Corpo\n\n#tag"),
        ("Corpo\r\n\r\n00:00 A\r\n00:30 B\r\n\r\nFim\r\n", "Corpo\r\n\r\nFim\r\n"),
        ("Corpo\n\nCapítulos:\n00:00 A\n00:30 B\n", "Corpo"),
        ("00:00 A\n00:30 B\nFim", "Fim"),
        ("Agenda\n20:00 Debate  \n", "Agenda\n20:00 Debate  \n"),
    ],
    ids=["com título", "CRLF", "no fim", "no começo", "não é lista"],
)
def test_tirar_a_lista_deixa_o_resto(texto, sem):
    assert sem_capitulos(texto) == sem


@pytest.mark.asyncio
async def test_com_tudo_certo_a_lista_sobe(corte, ia, monkeypatch):  # noqa: F811
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    _final_feito_de(corte, _INTEIRO)
    _medida(monkeypatch, 100.4)
    assert await _avisos_na_tela(corte) == []
    assert _linhas(await _o_que_sobe(monkeypatch)) == _BOA


@pytest.mark.asyncio
async def test_o_arquivo_que_nao_tem_a_duracao_do_registro_sobe_sem_a_lista(
    corte,  # noqa: F811
    ia,  # noqa: F811
    monkeypatch,
):
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    antes = await _descricao(corte)
    # O registro diz 112 s; o arquivo tem 100 s: as linhas são de outro vídeo.
    _final_feito_de(corte, [(1000.0, 1100.0), (1200.0, 1212.0)])
    _medida(monkeypatch, 100.0)
    avisos = await _avisos_na_tela(corte)
    assert "não tem a duração" in avisos[0] and "sobe sem eles" in avisos[1]
    assert "sobe sem eles" in (await _checagem("capitulos"))["detalhe"]
    subiu = await _o_que_sobe(monkeypatch)
    assert capitulos_da_descricao(subiu) == [] and "Corpo" in subiu
    assert await _descricao(corte) == antes


@pytest.mark.asyncio
async def test_sem_medir_o_arquivo_a_lista_nao_sobe(corte, ia, monkeypatch):  # noqa: F811
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    _final_feito_de(corte, _INTEIRO)
    _medida(monkeypatch, None)
    async with corte.sessoes() as db:
        meta = (await db.scalars(select(MetadadoCorte))).one()
        o_corte = await db.get(validacao_publicacao.Corte, "c1")
        _, subiria = await descricao_do_envio.para_subir(meta, o_corte)
        assert capitulos_da_descricao(subiria) == []


@pytest.mark.asyncio
async def test_a_lista_antiga_se_conserta_ao_publicar_sem_abrir_o_corte(
    corte,  # noqa: F811
    ia,  # noqa: F811
    monkeypatch,
):
    await corte.gerar_bruto()
    await _com_descricao(corte, _texto("00:00 Um", "00:44 Dois", "07:10 Três"))
    _final_feito_de(corte, _INTEIRO)
    _medida(monkeypatch, 100.0)
    avisos = " ".join(await _avisos_na_tela(corte))
    assert "tenta acertar ao enviar" in avisos and "se não der" in avisos
    ia.respostas = [_lugares(1, 4, 9)]
    certo = _texto("00:00 Um", "00:30 Dois", "01:20 Três")
    assert await _o_que_sobe(monkeypatch) == certo
    assert await _descricao(corte) == certo


async def _fora_do_ar():
    raise RuntimeError("IA fora do ar")


@pytest.mark.asyncio
@pytest.mark.parametrize("resposta", [_fora_do_ar, _lugares(1, 9, 4)], ids=["fora do ar", "errou"])
async def test_sem_conserto_sobe_sem_a_lista_e_o_texto_gravado_fica(
    corte,  # noqa: F811
    ia,  # noqa: F811
    monkeypatch,
    resposta,
):
    await corte.gerar_bruto()
    antes = _texto("00:00 Um", "00:44 Dois", "07:10 Três")
    await _com_descricao(corte, antes)
    _final_feito_de(corte, _INTEIRO)
    ia.respostas = [resposta]
    assert await _o_que_sobe(monkeypatch) == _SEM_LISTA
    assert await _descricao(corte) == antes


@pytest.mark.asyncio
async def test_lista_que_o_operador_entortou_nao_sobe_torta(corte, ia, monkeypatch):  # noqa: F811
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    _final_feito_de(corte, _INTEIRO)
    await _editar(corte, lambda d: d.replace("01:20 Assunto C", "05:20 Assunto C"))
    ia.respostas = [_fora_do_ar]
    assert capitulos_da_descricao(await _o_que_sobe(monkeypatch)) == []


@pytest.mark.asyncio
async def test_a_tela_nao_mede_o_mesmo_arquivo_de_novo(corte, ia, monkeypatch):  # noqa: F811
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    _final_feito_de(corte, _INTEIRO)
    _medida(monkeypatch, 100.0)
    for _ in range(3):
        await _avisos_na_tela(corte)
    assert validacao_publicacao.probe_duracao.await_count == 1
    video = corte.projetos / "p1" / "cortes" / "c1" / "upload_ready" / "video.mp4"
    video.write_bytes(b"outro render")
    await _avisos_na_tela(corte)
    assert validacao_publicacao.probe_duracao.await_count == 2


def test_a_descricao_do_arquivo_sobe_sem_capitulos():
    assert descricao_do_envio.do_arquivo("Corpo\n\n00:00 A\n00:30 B\n01:00 C\n") == "Corpo"


@pytest.mark.asyncio
async def test_a_situacao_dos_cortes_abre_com_uma_lista_por_consertar(corte, ia, monkeypatch):  # noqa: F811
    """A rota não carrega a transcrição, que é pesada: pedi-la derrubava a tela inteira."""
    await corte.gerar_bruto()
    await _com_descricao(corte, _texto("00:00 Um", "00:44 Dois", "07:10 Três"))
    _final_feito_de(corte, _INTEIRO)
    _medida(monkeypatch, 100.0)
    async with corte.sessoes() as db:
        o_corte = await db.get(validacao_publicacao.Corte, "c1")
        o_corte.status = "processado"
        await db.commit()
    async with corte.sessoes() as db:
        cortes = (await export_router.status_export("p1", db))["cortes"]
    item = next(c for c in cortes if c["corte_id"] == "c1")
    assert "tenta acertar ao enviar" in item["avisos_do_envio"][0]


# ── A tela diz o que o envio faz ────────────────────────────────────────────

_CURTO = _texto("00:00 A", "00:30 B", "00:35 Novo", "01:20 C")


@pytest.mark.asyncio
async def test_a_tela_avisa_do_conserto_com_a_medida_de_um_arquivo_de_verdade(
    corte,  # noqa: F811
    ia,  # noqa: F811
    monkeypatch,
):
    """O arquivo dura um pouco mais que a conta: isso não pode esconder a lista torta."""
    await corte.gerar_bruto()
    await _com_descricao(corte, _CURTO)
    await _registrar_no_inteiro(corte)
    _final_feito_de(corte, _INTEIRO)
    _medida(monkeypatch, 100.4)
    assert "tenta acertar ao enviar" in (await _avisos_na_tela(corte))[0]
    assert "tenta acertar ao enviar" in (await _checagem("capitulos"))["detalhe"]
    ia.respostas = [_lugares(1, 4, None, 9)]
    assert await _sobe_com(monkeypatch, 100.4) == _SEM_LISTA
    assert await _descricao(corte) == _CURTO
    # A segunda publicação não paga de novo, e a tela já diz o que vai acontecer.
    avisos = " ".join(await _avisos_na_tela(corte))
    assert '"B" tem menos de 10 segundos' in avisos and "sobe sem eles" in avisos
    async with corte.sessoes() as db:
        meta = (await db.scalars(select(MetadadoCorte))).one()
        o_corte = await db.get(validacao_publicacao.Corte, "c1")
        assert (await descricao_do_envio.para_subir(meta, o_corte))[1] == _SEM_LISTA
    assert len(ia.pedidos) == 1


async def _registrar_no_inteiro(bancada):  # noqa: F811
    async with bancada.sessoes() as db:
        (await db.scalars(select(MetadadoCorte))).one().capitulos_na_live = json.dumps(
            {"trechos": _INTEIRO}
        )
        await db.commit()


async def _sobe_com(monkeypatch, medida):
    """`_o_que_sobe` põe a medida em 100 s; aqui ela é a de um arquivo com emendas."""
    monkeypatch.setattr(validacao_publicacao, "medir_o_final", AsyncMock(return_value=medida))
    return await _o_que_sobe(monkeypatch)


@pytest.mark.asyncio
async def test_sem_medida_a_tela_diz_que_a_lista_nao_sobe(corte, ia, monkeypatch):  # noqa: F811
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    _final_feito_de(corte, _INTEIRO)
    monkeypatch.setattr(validacao_publicacao, "medir_o_final", AsyncMock(return_value=None))
    avisos = " ".join(await _avisos_na_tela(corte))
    assert "não deu para medir" in avisos and "sobe sem eles" in avisos
    assert not (await _checagem("capitulos"))["ok"]
    assert capitulos_da_descricao(await _sobe_com(monkeypatch, None)) == []


@pytest.mark.asyncio
async def test_a_lista_que_no_video_pronto_fica_com_dois_nao_sobe(corte, ia, monkeypatch):  # noqa: F811
    """No bruto ela está certa; o vídeo pronto, de outro bruto, não tem o trecho de um deles."""
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    _final_feito_de(corte, [(1000.0, 1029.0), (1079.0, 1100.0)])
    _medida(monkeypatch, 50.1)
    avisos = " ".join(await _avisos_na_tela(corte))
    assert "pede ao menos 3" in avisos and "sobe sem eles" in avisos
    assert capitulos_da_descricao(await _sobe_com(monkeypatch, 50.1)) == []


@pytest.mark.asyncio
@pytest.mark.parametrize(("medida", "sobe"), [(102.9, True), (103.2, False)])
async def test_a_sobra_aceita_cresce_com_as_emendas(corte, ia, monkeypatch, medida, sobe):  # noqa: F811
    """Cinquenta trechos: 1 s da ponta e um quadro (1/24 s) de cada um, 3,08 s."""
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    _final_feito_de(corte, [(1000.0 + 2 * k, 1002.0 + 2 * k) for k in range(50)])
    assert bool(capitulos_da_descricao(await _sobe_com(monkeypatch, medida))) is sobe


def test_sem_garantia_nenhuma_das_listas_sobe():
    texto = "00:00 A\n00:30 B\nnota\n00:00 X\n01:00 Y\n02:00 Z\nFim"
    assert sem_capitulos(texto) == "nota\nFim"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("medida", "motivo"),
    [(None, "não deu para medir"), (140.0, "não tem a duração")],
    ids=["sem medida", "outra duração"],
)
@pytest.mark.parametrize("registro", [_INTEIRO, None], ids=["com registro", "sem registro"])
async def test_o_arquivo_que_impede_a_lista_e_dito_antes_e_nao_paga_a_ia(
    corte,  # noqa: F811
    ia,  # noqa: F811
    monkeypatch,
    medida,
    motivo,
    registro,
):
    await corte.gerar_bruto()
    await _com_descricao(corte, _CURTO)
    _pronto(corte, registro)
    monkeypatch.setattr(validacao_publicacao, "medir_o_final", AsyncMock(return_value=medida))
    avisos = " ".join(await _avisos_na_tela(corte))
    assert motivo in avisos and "sobe sem eles" in avisos and "tenta acertar" not in avisos
    assert await _sobe_com(monkeypatch, medida) == _SEM_LISTA
    assert ia.pedidos == [] and await _descricao(corte) == _CURTO


@pytest.mark.asyncio
async def test_o_video_sem_registro_pede_a_conferencia_antes_do_conserto(corte, ia, monkeypatch):  # noqa: F811
    await corte.gerar_bruto()
    await _com_descricao(corte, _texto("00:00 A", "00:44 B", "01:10 C"))
    _pronto(corte, None)
    _medida(monkeypatch, 100.0)
    avisos = " ".join(await _avisos_na_tela(corte))
    assert "confira antes de publicar" in avisos and "tenta acertar ao enviar" in avisos
    ia.respostas = [_lugares(1, 4, 9)]
    assert _linhas(await _o_que_sobe(monkeypatch)) == ["00:00 A", "00:30 B", "01:20 C"]


def _pronto(bancada, registro):  # noqa: F811
    _final_feito_de(bancada, registro or [])
    if registro is None:
        pasta = bancada.projetos / "p1" / "cortes" / "c1" / "upload_ready"
        (pasta / "video.mp4.origem.json").unlink()
