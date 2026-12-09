"""D-1281, auditoria da rodada 1: o host de verdade, e o lote com longo e curto juntos.

- A faxina reconhece o instagram.com pelo HOST: uma URL que só cita
  "instagram.com" (o alerta 156 do CodeQL) não passa por aba do robô.
- Num lote com um Reels longo e um curto, só o longo larga a data: é o que
  prova que cada item tem a sua cópia do destino, em qualquer ordem.
"""

from __future__ import annotations

import pytest
from app.domain.publicacao.instagram_reels import aba_ja_cumpriu, no_instagram_com
from app.domain.publicacao.publicacao import Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.services import publicacao_lote as lote_svc

from tests.services.test_publicacao_lote_d564 import _rodar, ambiente  # noqa: F401
from tests.services.test_reels_longo_pelo_instagram_d1281 import (
    MARCA,
    QUANDO,
    _agendado_no_banco,
    _alongar,
    robos,  # noqa: F401
)


@pytest.mark.parametrize(
    ("url", "e_dele"),
    [
        ("https://www.instagram.com/", True),
        ("https://instagram.com/reels/abc/", True),
        ("https://instagram.com.outro.site/", False),
        ("https://outro.site/?volta=instagram.com", False),
        ("https://outro.site/instagram.com/", False),
        ("", False),
    ],
)
def test_o_instagram_com_e_reconhecido_pelo_host(url, e_dele):
    assert no_instagram_com(url) is e_dele


def test_aba_marcada_fora_do_instagram_com_nao_e_fechada_por_citar_o_nome():
    assert aba_ja_cumpriu("https://instagram.com.outro.site/", MARCA, False) is False


@pytest.mark.asyncio
@pytest.mark.parametrize("longo_primeiro", [True, False])
async def test_no_lote_misto_so_o_longo_larga_a_data(
    ambiente,  # noqa: F811
    robos,  # noqa: F811
    longo_primeiro,
):
    factory, raias = ambiente
    await _alongar(factory, "s1", 222.2)
    ordem = ["s1", "s2"] if longo_primeiro else ["s2", "s1"]

    lote = await lote_svc.criar(
        alvos=[(lote_svc.ALVO_SHORT, alvo) for alvo in ordem],
        plataformas=[Plataforma.INSTAGRAM_REELS],
        opcoes=lote_svc.OpcoesDoLote(instagram_assistido=True, agendamento=QUANDO),
    )
    await _rodar(raias)

    itens = {item.alvo_id: item for item in lote.itens}
    longo, curto = itens["s1"], itens["s2"]
    esperado = ["instagram.com", "suite"] if longo_primeiro else ["suite", "instagram.com"]
    assert robos == esperado
    assert all(item.estado is EstadoItem.PUBLICADO for item in lote.itens)
    assert longo.detalhe.startswith("publicado na hora")
    assert await _agendado_no_banco(factory, longo.registro_id) is None
    assert curto.detalhe == "publicado no Instagram Reels"
    assert curto.como_dict()["agendado_para"] == QUANDO.legivel()
    assert await _agendado_no_banco(factory, curto.registro_id) is not None
