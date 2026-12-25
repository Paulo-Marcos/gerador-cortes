"""RN-65: os campos que a medida pede e os que podem vir vazios. Sem rede."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from app.domain.publicacao.janela_da_medida import ConsultaDaMedida
from app.infrastructure import youtube_analytics as ya
from app.infrastructure import youtube_medida as ym


class _Pedido:
    def __init__(self, resposta):
        self.execute = lambda: resposta


def test_a_listagem_pede_o_status_que_diz_se_o_video_e_publico(monkeypatch):
    partes = []
    canal = {"id": "c", "contentDetails": {"relatedPlaylists": {"uploads": "p"}}}

    def _videos(part, id):
        partes.append(part)
        # Como a API: `status` só vem quando foi pedido.
        extra = {"status": {"privacyStatus": "public"}} if "status" in part.split(",") else {}
        return _Pedido({"items": [{"id": id, **extra}]})

    api = SimpleNamespace(
        channels=lambda: SimpleNamespace(list=lambda **_kw: _Pedido({"items": [canal]})),
        videos=lambda: SimpleNamespace(list=_videos),
    )
    monkeypatch.setattr(ya, "build", lambda *_a, **_kw: api)
    monkeypatch.setattr(ya, "_coletar_ids_da_playlist", lambda *_a: ["v"])
    _, [upload] = ya.listar_uploads(object())
    assert upload.publico is True


def test_contagem_vazia_e_so_daquele_video_e_nao_vira_zero(monkeypatch):
    nomes = ["video", "engagedViews", "views", "likes", "comments", "averageViewPercentage"]
    resposta = {
        "columnHeaders": [{"name": n} for n in nomes],
        "rows": [
            ["sem_engajadas", None, 100, 7, 3, 41.5],
            ["sem_retencao", 0, 0, 0, 0, None],
            ["inteiro", 80, 100, 7, 3, 41.5],
        ],
    }
    api = SimpleNamespace(reports=lambda: SimpleNamespace(query=lambda **_kw: _Pedido(resposta)))
    monkeypatch.setattr(ym, "build", lambda *_a, **_kw: api)
    ids = ("sem_engajadas", "sem_retencao", "inteiro")
    numeros = ym.ClienteDaMedida(object()).numeros(
        ConsultaDaMedida(date(2026, 9, 1), date(2026, 9, 28), ids)
    )
    assert numeros == {
        "sem_retencao": ym.NumerosDoVideo(0, 0, 0, 0, None),
        "inteiro": ym.NumerosDoVideo(100, 80, 7, 3, 41.5),
    }
