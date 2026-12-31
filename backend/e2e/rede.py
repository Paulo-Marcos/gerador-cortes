"""Esperar a tela assentar sem depender de um vídeo terminar de baixar.

O `networkidle` do Playwright conta todo pedido aberto. Um vídeo pode ficar aberto para
sempre com a tela pronta: o navegador baixa o começo, já consegue tocar, e segura a conexão
até alguém dar o play. Aqui a regra é a mesma (nenhum pedido por meio segundo), sem os vídeos.
"""

from __future__ import annotations

import time
from weakref import WeakKeyDictionary

from playwright.sync_api import Page, Request

_CALADA_S = 0.5
_PRAZO_S = 30
_PASSO_MS = 50


class _Rede:
    """Os pedidos de uma página que ainda não terminaram, e quando ela se mexeu por último."""

    def __init__(self, pagina: Page) -> None:
        self.abertos: set[Request] = set()
        self.mexeu_em = time.monotonic()
        pagina.on("request", self._abriu)
        pagina.on("requestfinished", self._fechou)
        pagina.on("requestfailed", self._fechou)

    def _abriu(self, pedido: Request) -> None:
        if pedido.resource_type != "media":
            self.abertos.add(pedido)
            self.mexeu_em = time.monotonic()

    def _fechou(self, pedido: Request) -> None:
        if pedido in self.abertos:
            self.abertos.remove(pedido)
            self.mexeu_em = time.monotonic()

    def calada(self) -> bool:
        return not self.abertos and time.monotonic() - self.mexeu_em >= _CALADA_S


_REDES: WeakKeyDictionary[Page, _Rede] = WeakKeyDictionary()


def ouvir_a_rede(pagina: Page) -> None:
    """Chame antes do primeiro `goto`: pedido anterior a ela não é visto."""
    if pagina not in _REDES:
        _REDES[pagina] = _Rede(pagina)


def esperar_a_rede_calar(pagina: Page, prazo_s: float = _PRAZO_S) -> None:
    rede = _REDES[pagina]
    limite = time.monotonic() + prazo_s
    while True:
        # É o que deixa o Playwright entregar os eventos: sem isto, o pedido que acabou de
        # sair ainda não foi visto.
        pagina.wait_for_timeout(_PASSO_MS)
        if rede.calada():
            return
        if time.monotonic() > limite:
            abertos = sorted(p.url for p in rede.abertos)
            raise TimeoutError(f"a rede não calou em {prazo_s} s; em aberto: {abertos}")
