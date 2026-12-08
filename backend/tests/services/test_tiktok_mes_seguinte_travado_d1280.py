"""D-1280: o "Next month" travado no calendario do TikTok vira "fora da janela".

O TikTok so agenda numa janela curta. Quando o mes seguinte nao tem dia
agendavel, ele deixa o botao "Next month" travado — e o clique do Playwright
fica esperando um botao que nunca habilita, ate estourar com o `TimeoutError`
cru na tela e o lote parado. Aqui o duble encena esse botao: o clique levanta
como o Playwright levanta.
"""

from datetime import datetime, timedelta

import pytest
from app.domain.publicacao.agendamento import Agendamento
from app.domain.publicacao.tiktok_studio import Passo, RoteiroInterrompido
from app.services import capa_no_tiktok_studio, tiktok_studio

from tests.services.test_tiktok_studio_d537 import PaginaFalsa, _rodar


class TimeoutDoPlaywright(Exception):
    """Como o Playwright conta o botao que nunca ficou clicavel."""


class PaginaComMesTravado(PaginaFalsa):
    """O dia pedido nao esta no mes visivel, e o "Next month" nao vira."""

    def __init__(self, agendamento: Agendamento):
        super().__init__()
        self.mes_visivel = agendamento.quando.strftime("%Y-%m")
        self.opcoes_ausentes = {f"dia_do_calendario:{agendamento.dia()}"}
        self.espera_do_mes: float | None = None

    def clicar(self, alvo, *, segundos):
        if alvo == "mes_seguinte":
            self.chamadas.append(("clicar", alvo))
            self.espera_do_mes = segundos
            raise TimeoutDoPlaywright(
                f"Locator.click: Timeout {int(segundos * 1000)}ms exceeded. "
                "waiting for element to be visible, enabled and stable"
            )
        super().clicar(alvo, segundos=segundos)


@pytest.fixture
def arquivos(tmp_path):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"mp4")
    capa = tmp_path / "capa.png"
    capa.write_bytes(b"png")
    return video, capa


@pytest.fixture(autouse=True)
def sem_espera(monkeypatch):
    monkeypatch.setattr(tiktok_studio, "INTERVALO_DO_ENVIO", 0.0)
    monkeypatch.setattr(capa_no_tiktok_studio, "SEGUNDOS_PARA_A_MINIATURA", 0.05)
    monkeypatch.setattr(capa_no_tiktok_studio, "INTERVALO_DA_MINIATURA", 0.0)


def _amanha() -> Agendamento:
    dia = datetime.now().astimezone() + timedelta(days=1)
    return Agendamento.de_texto(f"{dia.strftime('%Y-%m-%d')}T14:05")


def test_mes_que_nao_vira_interrompe_no_agendamento_com_o_dia_fora_da_janela(arquivos):
    agendamento = _amanha()
    pagina = PaginaComMesTravado(agendamento)

    with pytest.raises(RoteiroInterrompido) as erro:
        _rodar(pagina, arquivos, agendamento=agendamento)

    assert erro.value.passo == Passo.AGENDAMENTO
    assert "nao esta selecionavel" in str(erro.value)
    assert agendamento.legivel() in str(erro.value)


def test_o_mes_seguinte_espera_pouco(arquivos):
    """Botao travado nao destrava esperando: 15 s so adiavam o mesmo fim."""
    agendamento = _amanha()
    pagina = PaginaComMesTravado(agendamento)

    with pytest.raises(RoteiroInterrompido):
        _rodar(pagina, arquivos, agendamento=agendamento)

    assert ("clicar", "mes_seguinte") in pagina.chamadas
    assert pagina.espera_do_mes is not None
    assert pagina.espera_do_mes <= 3.0


def test_qualquer_falha_do_agendamento_vira_o_passo_e_nao_o_erro_cru(arquivos):
    """A rede de seguranca: o campo da data que some tambem cai no passo certo."""
    agendamento = _amanha()
    pagina = PaginaFalsa(falhar={"campo_da_data"})
    pagina.mes_visivel = agendamento.quando.strftime("%Y-%m")

    with pytest.raises(RoteiroInterrompido) as erro:
        _rodar(pagina, arquivos, agendamento=agendamento)

    assert erro.value.passo == Passo.AGENDAMENTO
