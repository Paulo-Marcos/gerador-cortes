"""RN-65: o que a medida pede ao YouTube Analytics e como lê a resposta. Sem rede."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest
from app.domain.publicacao.janela_da_medida import ConsultaDaMedida
from app.infrastructure import youtube_analytics as ya
from app.infrastructure import youtube_medida as ym
from googleapiclient.errors import HttpError

CONSULTA = ConsultaDaMedida(date(2026, 9, 1), date(2026, 9, 28), ("a", "b"))
METRICAS = ["engagedViews", "views", "likes", "comments", "averageViewPercentage"]


class _Api:
    """`reports().query(**pedido).execute()`, guardando o pedido."""

    def __init__(self, resposta):
        self.resposta = resposta
        self.pedido: dict = {}

    def reports(self):
        return self

    def query(self, **pedido):
        self.pedido = pedido
        return self

    def execute(self):
        if isinstance(self.resposta, Exception):
            raise self.resposta
        return self.resposta


def _cliente(monkeypatch, resposta) -> tuple[ym.ClienteDaMedida, _Api]:
    api = _Api(resposta)
    monkeypatch.setattr(ym, "build", lambda *_a, **_kw: api)
    return ym.ClienteDaMedida(object()), api


def _relatorio(dimensao, linhas) -> dict:
    return {"columnHeaders": [{"name": n} for n in [dimensao, *METRICAS]], "rows": linhas}


def _erro_http(status: int) -> HttpError:
    return HttpError(SimpleNamespace(status=status, reason="x"), b"{}")


def test_pede_so_a_janela_do_canal_proprio_com_a_metrica_comparavel(monkeypatch):
    cliente, api = _cliente(monkeypatch, _relatorio("video", [["a", 80, 100, 7, 3, 41.5]]))
    numeros = cliente.numeros(CONSULTA)
    assert api.pedido["ids"] == "channel==MINE"
    assert (api.pedido["startDate"], api.pedido["endDate"]) == ("2026-09-01", "2026-09-28")
    assert api.pedido["filters"] == "video==a,b"
    assert api.pedido["metrics"].split(",") == METRICAS
    # O vídeo sem linha fica de fora: quem chama decide se é zero ou falha.
    assert numeros == {"a": ym.NumerosDoVideo(100, 80, 7, 3, 41.5)}


def test_o_ultimo_dia_completo_e_o_ultimo_que_veio(monkeypatch):
    linhas = [["2026-12-20", 1, 1, 0, 0, 1.0], ["2026-12-22", 1, 1, 0, 0, 1.0]]
    cliente, _ = _cliente(monkeypatch, _relatorio("day", linhas))
    assert cliente.ultimo_dia_completo(date(2026, 12, 25)) == date(2026, 12, 22)


def test_sem_nenhum_dia_nao_inventa_data(monkeypatch):
    cliente, _ = _cliente(monkeypatch, {"columnHeaders": []})
    assert cliente.ultimo_dia_completo(date(2026, 12, 25)) is None


def test_consulta_recusada_se_distingue_da_cota_e_da_rede(monkeypatch):
    cliente, _ = _cliente(monkeypatch, _erro_http(400))
    with pytest.raises(ym.ConsultaRecusada):
        cliente.numeros(CONSULTA)
    for causa in (_erro_http(403), _erro_http(500), TimeoutError("sem rede")):
        cliente, _ = _cliente(monkeypatch, causa)
        with pytest.raises(ya.YoutubeAnalyticsError) as erro:
            cliente.numeros(CONSULTA)
        assert not isinstance(erro.value, ym.ConsultaRecusada)


def test_a_listagem_do_canal_diz_se_o_video_e_publico():
    def upload(status):
        return ya._upload_de_item({"id": "v", **status})

    assert upload({"status": {"privacyStatus": "public"}}).publico is True
    agendado = {"status": {"privacyStatus": "private", "publishAt": "2030-01-01T00:00:00Z"}}
    assert upload(agendado).publico is False
    assert upload({}).publico is False
