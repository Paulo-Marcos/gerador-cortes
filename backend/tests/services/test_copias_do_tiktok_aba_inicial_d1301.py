"""A aba com que o Chrome do robô nasce não segura a faxina das cópias (D-1301).

A D-598 apaga a cópia do vídeo que o TikTok Studio guarda no IndexedDB do
perfil, e desiste enquanto houver uma aba em `tiktokstudio/upload`: num lote,
ali pode estar o próximo vídeo esperando o Publicar. Só que o Chrome do robô
NASCIA nessa URL — a aba de lançamento, que ninguém usa e que só fecha no fim
do lote (D-1003). Com ela aberta, as duas faxinas recusavam sempre, e a PROD
juntou 1,84 GB de MP4 no perfil (17/12/2026).

O dublê aqui é o Chrome como ele se comporta: a primeira sessão com `abrir_em`
cria a aba de lançamento naquela URL, e o roteiro abre a sua e a marca.
"""

import asyncio
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.domain.publicacao.conta_do_destino import Conta
from app.services import conta_do_destino, navegador_assistido, navegador_do_robo, tiktok_studio

LIMPAR = "Storage.clearDataForOrigin"


class AbaFalsa:
    def __init__(self, url: str = "about:blank") -> None:
        self.url = url
        self.nome = ""  # window.name: a marca do roteiro (D-564)

    def evaluate(self, script: str, *argumentos):
        return self.nome


class ChromeFalso:
    """Um Chrome por perfil: nasce com a aba de lançamento e guarda as abas."""

    def __init__(self) -> None:
        self.contexto = SimpleNamespace(pages=[], new_page=self._nova_aba)
        self.contexto.new_cdp_session = lambda _aba: SimpleNamespace(send=self._enviar)
        self.enviados: list[str] = []
        self.nasceu_em: str | None = None

    def _nova_aba(self) -> AbaFalsa:
        aba = AbaFalsa()
        self.contexto.pages.append(aba)
        return aba

    def _enviar(self, metodo: str, _parametros: dict) -> None:
        self.enviados.append(metodo)

    @contextmanager
    def sessao(self, _perfil, *, abrir_em=None, executavel=None):
        abriu_agora = abrir_em is not None and self.nasceu_em is None
        if abriu_agora:
            self.nasceu_em = abrir_em
            self.contexto.pages.append(AbaFalsa(abrir_em))
        yield SimpleNamespace(contexts=[self.contexto]), abriu_agora


@pytest.fixture
def chrome(monkeypatch, tmp_path):
    falso = ChromeFalso()
    monkeypatch.setattr(navegador_assistido, "sessao_no_chrome", falso.sessao)
    monkeypatch.setattr(tiktok_studio, "sessao_no_chrome", falso.sessao)
    monkeypatch.setattr(tiktok_studio, "perfil_do_chrome", lambda: tmp_path / "perfil")
    monkeypatch.setattr(tiktok_studio, "executavel_escolhido", lambda: None)
    monkeypatch.setattr(navegador_do_robo, "executavel_escolhido", lambda: None)
    monkeypatch.setitem(conta_do_destino._LEITORES, "tiktok", lambda _c: Conta("conta-1"))
    monkeypatch.setattr(conta_do_destino, "conferir_conta", lambda *_a: None)

    def roteiro(pagina, *, marca, **_k):
        # O que o roteiro real faz com a aba dele: vai ao upload e a marca.
        pagina._page.url = tiktok_studio.URL_DO_UPLOAD
        pagina._page.nome = marca
        return {}

    monkeypatch.setattr(tiktok_studio, "executar_roteiro", roteiro)
    return falso


def _subir(tmp_path: Path, marca: str) -> None:
    video = tmp_path / f"{marca}.mp4"
    video.write_bytes(b"mp4")
    asyncio.run(tiktok_studio.subir_assistido(video=video, legenda="legenda", marca=marca))


def _operador_publica(chrome: ChromeFalso, marca: str, monkeypatch) -> bool:
    """A vigília de `marca` vê a aba dela sair do upload, como no Publicar."""
    aba = next(a for a in chrome.contexto.pages if a.nome == marca)
    aba.url = "https://www.tiktok.com/tiktokstudio/content"
    monkeypatch.setattr(
        tiktok_studio, "fechar_aba", lambda alvo: chrome.contexto.pages.remove(alvo)
    )
    monkeypatch.setattr(
        tiktok_studio, "vigiar_aba", lambda _alvo, _s, _parar, conferir, **_k: conferir()
    )
    return tiktok_studio._vigiar_publicacao(5, marca)


def test_o_chrome_do_robo_nao_nasce_na_pagina_de_upload(chrome, tmp_path):
    _subir(tmp_path, "cortadorlive-a")

    assert chrome.nasceu_em is not None
    assert tiktok_studio.TRECHO_DA_ABA_DE_UPLOAD not in chrome.nasceu_em


def test_antes_de_subir_a_sobra_do_envio_anterior_sai(chrome, tmp_path):
    _subir(tmp_path, "cortadorlive-a")

    assert chrome.enviados == [LIMPAR]


def test_depois_de_publicar_a_copia_sai_com_a_aba_inicial_aberta(chrome, tmp_path, monkeypatch):
    _subir(tmp_path, "cortadorlive-a")
    chrome.enviados.clear()

    assert _operador_publica(chrome, "cortadorlive-a", monkeypatch) is True

    assert chrome.enviados == [LIMPAR]
    assert len(chrome.contexto.pages) == 1  # só a de lançamento, que sai no fim do lote


def test_com_o_proximo_do_lote_esperando_o_publicar_nada_sai(chrome, tmp_path, monkeypatch):
    _subir(tmp_path, "cortadorlive-a")
    _subir(tmp_path, "cortadorlive-b")
    chrome.enviados.clear()

    assert _operador_publica(chrome, "cortadorlive-a", monkeypatch) is True

    assert chrome.enviados == []
