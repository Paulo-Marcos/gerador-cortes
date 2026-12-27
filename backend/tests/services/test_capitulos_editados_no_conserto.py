"""O operador mexe na lista em volta do conserto automático, e o gesto dele vale (RN-74)."""

import asyncio
import json

import pytest
from app.models import Projeto
from app.routers import metadados as rotas
from app.services import arranjo

from tests.services.test_capitulos_pontuais import (
    _POR_PONTO,
    _com_descricao,
    _editar,
    _gerar,
    _lugares,
    _na_tela,
    _salvar_na_tela,
    _texto,
    bancada,
    corte,
    ia,
)
from tests.services.test_capitulos_seguem_o_video import _descricao, _linhas

__all__ = ["bancada", "corte", "ia"]

_ANTIGA = _texto("00:00 Um", "00:44 Dois", "01:10 Três")


@pytest.mark.asyncio
async def test_o_titulo_mudado_durante_o_conserto_fica_com_o_tempo_certo(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    await _com_descricao(corte, _ANTIGA)
    ia.respostas = [_lugares(1, 4, 9)]
    assert await rotas.consertar_capitulos("c1") == {"consertou": True}
    # A tela ainda tem os tempos velhos, e o operador segue digitando nela.
    for titulo in ("Dois!", "Dois!!"):
        await _salvar_na_tela(corte, _ANTIGA.replace("Dois", titulo))
        assert await _descricao(corte) == _texto("00:00 Um", f"00:30 {titulo}", "01:20 Três")


@pytest.mark.asyncio
async def test_uma_letra_na_lista_com_registro_nao_paga_o_conserto_de_novo(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    await _editar(corte, lambda d: d.replace("01:20", "02:20"))
    ia.respostas = [_lugares(1, 4, None)]
    assert await rotas.consertar_capitulos("c1") == {"consertou": False}
    await _salvar_na_tela(corte, (await _descricao(corte)).replace("Assunto B", "Assunto Bê"))
    tela = await _na_tela(corte)
    assert tela["conserto_que_nao_deu"] and not tela["capitulos_a_consertar"]


@pytest.mark.asyncio
async def test_depois_do_conserto_que_so_confirmou_da_para_voltar_atras(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    certa = _texto("00:00 Um", "00:30 Dois", "01:20 Três")
    await _com_descricao(corte, certa)
    ia.respostas = [_lugares(1, 4, 9)]
    await rotas.consertar_capitulos("c1")
    await _salvar_na_tela(corte, certa.replace("00:30", "00:41"))
    await _salvar_na_tela(corte, certa)
    assert await _descricao(corte) == certa


@pytest.mark.asyncio
async def test_a_lista_do_desfazer_com_os_mesmos_horarios_nao_e_tela_atrasada(corte, ia):  # noqa: F811
    """O Refazer deu os mesmos horários, e o bruto novo os mudou: o Desfazer traz a antiga."""
    await corte.gerar_bruto()
    antiga = _texto("00:00 Um", "00:30 Dois", "01:20 Três")
    await _com_descricao(corte, antiga)
    ia.respostas = [_lugares(1, None, 9), {"chapters": _POR_PONTO}]
    await rotas.consertar_capitulos("c1")
    await rotas.refazer_os_capitulos("c1")
    await corte.remover_trecho((1005, 1025))
    await corte.gerar_bruto()
    await _salvar_na_tela(corte, antiga)
    assert await _descricao(corte) == antiga
    assert (await _na_tela(corte))["conserto_que_nao_deu"]


@pytest.mark.asyncio
async def test_mudar_um_de_dois_titulos_iguais_nao_muda_o_outro(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    antes = _texto("00:00 Um", "00:44 Pausa", "01:10 Pausa")
    await _com_descricao(corte, antes)
    ia.respostas = [_lugares(1, 4, 9)]
    await rotas.consertar_capitulos("c1")
    await _salvar_na_tela(corte, antes.replace("01:10 Pausa", "01:10 Fim"))
    assert await _descricao(corte) == _texto("00:00 Um", "00:30 Pausa", "01:20 Fim")


@pytest.mark.asyncio
async def test_reabrir_o_corte_com_o_conserto_em_voo_espera_por_ele(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    await _com_descricao(corte, _ANTIGA)
    comecou, segue = asyncio.Event(), asyncio.Event()

    async def pensando():
        comecou.set()
        await segue.wait()
        return _lugares(1, 4, 9)

    ia.respostas = [pensando]
    primeiro = asyncio.create_task(rotas.consertar_capitulos("c1"))
    await comecou.wait()
    segundo = asyncio.create_task(rotas.consertar_capitulos("c1"))
    await asyncio.sleep(0.05)
    assert not segundo.done()
    segue.set()
    assert await primeiro == {"consertou": True}
    assert await segundo == {"consertou": True}
    assert len(ia.pedidos) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("lugares", [(1, None, 9), (1, 4, 5)], ids=["sem ponto", "curto demais"])
async def test_o_motivo_cita_o_capitulo_que_ficou_sem_lugar(corte, ia, lugares):  # noqa: F811
    async with corte.sessoes() as db:
        # Um ponto a cada 5 s, para dois capítulos caberem perto demais.
        fala = [{"start": s, "end": s + 5, "texto": f"fala {s}."} for s in range(1000, 1100, 5)]
        (await db.get(Projeto, "p1")).transcricao_raw = json.dumps(fala)
        await db.commit()
    await corte.gerar_bruto()
    await _com_descricao(corte, _ANTIGA)
    ia.respostas = [_lugares(*lugares)]
    await rotas.consertar_capitulos("c1")
    assert '"Dois"' in (await _na_tela(corte))["conserto_que_nao_deu"]


@pytest.mark.asyncio
async def test_titulo_corrigido_na_tela_que_nao_viu_o_bloco_mudar_de_lugar(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    await _gerar(ia, _POR_PONTO)
    da_tela = await _descricao(corte)
    await arranjo.dividir("c1", 1080.0)
    await arranjo.mover("c1", 1, 0)
    await corte.gerar_bruto()
    await _salvar_na_tela(corte, da_tela.replace("Assunto B", "Assunto Bê"))
    linhas = _linhas(await _descricao(corte))
    assert linhas == ["00:00 Assunto C", "00:20 Assunto A", "00:50 Assunto Bê"]


@pytest.mark.asyncio
async def test_titulo_corrigido_quando_um_capitulo_saiu_e_outro_voltou(corte, ia):  # noqa: F811
    await corte.gerar_bruto()
    quatro = _texto("00:00 A", "00:20 B", "00:40 C", "01:00 D")
    await _com_descricao(corte, quatro)
    ia.respostas = [_lugares(1, 3, 5, 7)]
    await rotas.consertar_capitulos("c1")
    await corte.remover_trecho((1060, 1100))
    await corte.gerar_bruto()
    da_tela = await _descricao(corte)
    assert _linhas(da_tela) == ["00:00 A", "00:20 B", "00:40 C"]
    await corte.remover_trecho((1020, 1040))
    await corte.gerar_bruto()
    assert _linhas(await _descricao(corte)) == ["00:00 A", "00:20 C", "00:40 D"]
    await _salvar_na_tela(corte, da_tela.replace(" C", " Cê"))
    assert _linhas(await _descricao(corte)) == ["00:00 A", "00:20 Cê", "00:40 D"]
