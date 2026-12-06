"""A confirmação do agendamento no Business Suite espera PELA aba (D-1276).

No Playwright síncrono, `page.url` devolve o valor guardado: ele só muda quando o
cliente lê o evento de navegação, e isso só acontece durante uma chamada à página.
Esperar com `time.sleep` deixava a URL parada no criador de Reels, e o robô dava
"nao vi a lista de agendados" num Reel que tinha sido agendado.
"""

from __future__ import annotations

import pytest
from app.domain.publicacao.business_suite_reels import RoteiroInterrompido
from app.services import business_suite_reels as robo

COMPOSITOR = "https://business.facebook.com/latest/reels_composer?asset_id=1"
AGENDADOS = "https://business.facebook.com/latest/posts/scheduled_posts?asset_id=1"


class AbaSincrona:
    """Como o Playwright síncrono: a navegação só aparece depois de uma espera na página."""

    def __init__(self) -> None:
        self._url = COMPOSITOR
        self._navegacao_pendente = ""

    def clicar(self, alvo, *, segundos):
        if alvo == "botao_agendar":
            self._navegacao_pendente = AGENDADOS

    def url_atual(self):
        return self._url

    def aguardar(self, segundos):
        if self._navegacao_pendente:
            self._url, self._navegacao_pendente = self._navegacao_pendente, ""


@pytest.fixture(autouse=True)
def prazo_curto(monkeypatch):
    monkeypatch.setattr(robo, "SEGUNDOS_PARA_CONFIRMAR", 0.2)
    monkeypatch.setattr(robo, "INTERVALO_DA_CONFIRMACAO", 0.01)


def test_ve_a_lista_de_agendados_que_chega_depois_do_clique():
    aba = AbaSincrona()

    robo._confirmar_agendamento(aba)

    assert aba.url_atual() == AGENDADOS


def test_sem_navegacao_continua_pedindo_para_conferir():
    class AbaQueNaoSai(AbaSincrona):
        def clicar(self, alvo, *, segundos):
            pass

    with pytest.raises(RoteiroInterrompido, match="lista de agendados nao abriu"):
        robo._confirmar_agendamento(AbaQueNaoSai())


def test_aba_que_morre_na_espera_pede_para_conferir():
    """Depois do clique o Reel pode ter sido agendado: nunca um erro genérico."""

    class AbaQueFecha(AbaSincrona):
        def aguardar(self, segundos):
            raise RuntimeError("Target page, context or browser has been closed")

    with pytest.raises(RoteiroInterrompido) as erro:
        robo._confirmar_agendamento(AbaQueFecha())

    assert erro.value.passo is robo.Passo.PUBLICAR


def test_a_espera_da_pagina_real_passa_pelo_navegador():
    esperas: list[float] = []

    class PageFalsa:
        def wait_for_timeout(self, ms):
            esperas.append(ms)

    robo.PaginaDoBusinessSuite(PageFalsa(), robo.SELETORES).aguardar(1.5)

    assert esperas == [1500]
