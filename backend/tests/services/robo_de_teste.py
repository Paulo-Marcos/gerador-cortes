"""O Chrome do robô, de mentira: o teste diz se ele abre e em que ponto o roteiro para.

Os três robôs rodam de verdade até `executar_roteiro`; só o navegador, a leitura da
conta e o roteiro são trocados. Assim a ordem real (conferir a conta, abrir, subir) está
no caminho, e é ela que decide se repetir é seguro.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

from app.services import (
    abas_do_robo,
    business_suite_reels,
    conta_do_destino,
    instagram_reels,
    navegador_assistido,
    tiktok_studio,
)
from app.services.falhas_do_navegador import NavegadorIndisponivel

ROBOS = (tiktok_studio, instagram_reels, business_suite_reels)
NAO_ABRIU = r"o Chrome nao abriu em C:\Users\Ana\canais\x\browser"


class ChromeDeMentira:
    def __init__(self) -> None:
        self.aberturas: list[str] = []
        self.uploads: list[str] = []
        self.falhas_ao_abrir: list[Exception] = []
        self.falhas_ao_conectar: list[Exception] = []
        self.falhas_do_roteiro: list[Exception] = []
        self.ao_abrir = lambda: None

    def nao_abre(self, vezes: int) -> None:
        self.falhas_ao_abrir = [NavegadorIndisponivel(NAO_ABRIU) for _ in range(vezes)]

    # ── o que o robô chama ──

    def garantir(self, _perfil, url, executavel=None):
        self.aberturas.append(url)
        self.ao_abrir()
        if self.falhas_ao_abrir:
            raise self.falhas_ao_abrir.pop(0)
        return True

    def start(self):
        return self

    @property
    def chromium(self):
        return self

    def connect_over_cdp(self, _url):
        if self.falhas_ao_conectar:
            raise self.falhas_ao_conectar.pop(0)
        contexto = types.SimpleNamespace(pages=[], new_page=lambda: None)
        return types.SimpleNamespace(contexts=[contexto])

    def stop(self):
        pass

    def roteiro(self, _pagina, *, video, **_opcoes):
        self.uploads.append(Path(video).name)
        if self.falhas_do_roteiro:
            raise self.falhas_do_roteiro.pop(0)
        return {"passo": "publicar", "publicado": True, "avisos": []}


def instalar(monkeypatch) -> ChromeDeMentira:
    chrome = ChromeDeMentira()
    playwright = types.ModuleType("playwright.sync_api")
    playwright.sync_playwright = lambda: chrome  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setitem(sys.modules, "playwright.sync_api", playwright)
    monkeypatch.setattr(navegador_assistido, "garantir_chrome", chrome.garantir)
    monkeypatch.setattr(navegador_assistido, "porta_do_chrome", lambda _perfil: 9333)
    monkeypatch.setattr(conta_do_destino, "conferir_conta", lambda _destino, _logada: None)
    monkeypatch.setattr(abas_do_robo, "fechar_abas_que_sobraram", lambda *_a: 0)
    for robo in ROBOS:
        monkeypatch.setattr(robo, "perfil_do_chrome", lambda: Path("perfil"))
        monkeypatch.setattr(robo, "executar_roteiro", chrome.roteiro)
    return chrome
