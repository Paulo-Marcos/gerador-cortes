"""RN-54 no caso comum: o lote terminou e continua na memória (#579).

O backend segue no ar e `lote_atual()` ainda aponta para o lote. Só o lote que a
máquina está subindo fica fora da lista; o que terminou em "sua vez" espera o
operador, e tem de aparecer, vencer e aceitar os dois gestos.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from app.domain.publicacao.publicacao import ModoPublicacao, Plataforma
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.services import pendencias_de_publicacao, publicacao_lote
from app.services import publicacao_destinos as destinos

from tests.services.test_pendencias_de_publicacao import fila  # noqa: F401
from tests.services.test_trava_de_capa_nos_caminhos import ambiente  # noqa: F401


class _DestinoManual(destinos.Destino):
    """Deixa o pacote pronto e a vez com o operador, como o TikTok sem o robô."""

    modo = ModoPublicacao.MANUAL
    plataforma = Plataforma.TIKTOK

    async def publicar(self, pacote):
        return {"plataforma": self.plataforma.value, "modo": self.modo.value}


@pytest.mark.asyncio
async def test_o_lote_terminado_na_memoria_aparece_vence_e_aceita_os_gestos(
    ambiente,  # noqa: F811
    fila,  # noqa: F811
    monkeypatch,
):
    monkeypatch.setitem(destinos._REGISTRO, Plataforma.TIKTOK, _DestinoManual())
    await ambiente.dar_capa()
    lote = await ambiente.rodar_lote([("short", "s1")], [Plataforma.TIKTOK])
    (item,) = lote.itens
    assert item.estado is EstadoItem.SUA_VEZ
    assert lote.terminou
    assert publicacao_lote.lote_atual() is lote

    entrada = datetime.utcnow()

    def passar(dias: int) -> None:
        quando = entrada + timedelta(days=dias, minutes=1)
        monkeypatch.setattr(pendencias_de_publicacao, "_agora", lambda: quando)

    passar(dias=0)
    assert fila.ids() == ([item.registro_id], [])

    assert fila.pedir("dispensar", item.registro_id).status_code == 200
    assert fila.ids() == ([], [item.registro_id])
    assert fila.pedir("retomar", item.registro_id).status_code == 200
    assert fila.ids() == ([item.registro_id], [])

    passar(dias=16)
    assert fila.ids() == ([], [item.registro_id])
    assert fila.pedir("retomar", item.registro_id).status_code == 200
    assert fila.ids() == ([item.registro_id], [])
