"""D-1335: a tela do operador mostra o caminho do arquivo; o que se guarda para a
estatística e o que vai ao log continuam sem as pastas (RN-55)."""

import logging

import pytest
from app.domain.publicacao.publicacao import Plataforma
from app.models import ErroDoRobo, PublicacaoShort
from app.services import publicacao_destinos as destinos
from app.services.falhas_do_navegador import NavegadorIndisponivel
from sqlalchemy import select

from tests.services.test_erros_do_robo import AGORA, app, chrome, ler, rodar  # noqa: F401
from tests.services.test_trava_de_capa_nos_caminhos import ambiente, cliente  # noqa: F401

CAMINHO = r"C:\Users\Ana\canais\x\browser\chrome.exe"
SEGREDO = "sk-valorDeMentira1234567890"


async def _falhar_com(app, mensagem: str):  # noqa: F811
    app.chrome.falhas_ao_abrir = [NavegadorIndisponivel(mensagem) for _ in range(2)]
    item = await rodar(app, ("short", "s1"), Plataforma.TIKTOK)
    async with app.fabrica() as db:
        registro = await db.get(PublicacaoShort, item.registro_id)
        erro = (await db.scalars(select(ErroDoRobo))).one()
    return item, registro, erro


@pytest.mark.asyncio
async def test_a_tela_mostra_o_caminho_inteiro_e_a_tabela_e_o_log_nao(app, caplog):  # noqa: F811
    with caplog.at_level(logging.INFO):
        item, registro, erro = await _falhar_com(app, f"nao achei {CAMINHO}")

    assert item.detalhe == registro.detalhe
    assert f"nao achei {CAMINHO}" in item.detalhe
    assert "nao achei chrome.exe" in erro.mensagem
    assert "Ana" not in erro.mensagem
    assert ler(app)["recentes"][0]["mensagem"] == erro.mensagem
    assert "nao achei chrome.exe" in caplog.text
    assert "Ana" not in caplog.text


@pytest.mark.asyncio
async def test_o_segredo_nao_aparece_na_tela_nem_na_tabela(app):  # noqa: F811
    item, registro, erro = await _falhar_com(app, f"{CAMINHO} recusou api_key={SEGREDO}")

    for texto in (item.detalhe, registro.detalhe, erro.mensagem):
        assert SEGREDO not in texto
        assert "[oculto]" in texto
    assert CAMINHO in item.detalhe


@pytest.mark.asyncio
async def test_a_falha_sem_texto_mostra_o_nome_da_classe(app, monkeypatch):  # noqa: F811
    async def estoura(*_args, **_opcoes):
        raise TimeoutError

    monkeypatch.setattr(destinos, "preparar_envio", estoura)

    item = await rodar(app, ("short", "s1"), Plataforma.TIKTOK)

    assert item.detalhe == "TimeoutError"


@pytest.mark.asyncio
async def test_o_envio_antigo_com_caminho_na_tela_sai_sem_ele_na_lista_de_erros(app):  # noqa: F811
    async with app.fabrica() as db, db.begin():
        db.add(
            PublicacaoShort(
                id="antigo",
                alvo_tipo="short",
                alvo_id="s1",
                plataforma=Plataforma.TIKTOK.value,
                estado="erro",
                modo="",
                detalhe=f"nao achei {CAMINHO}",
                atualizado_em=AGORA,
            )
        )

    assert ler(app)["recentes"][0]["mensagem"] == "nao achei chrome.exe"
