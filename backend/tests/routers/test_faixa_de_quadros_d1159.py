"""D-1159: as rotas da filmstrip — o plano em JSON e o sprite como imagem."""

import pytest
from app.domain.compartilhado.erros import NaoEncontrado
from app.routers import faixa_de_quadros as rota
from app.routers.errors import registrar_tratadores
from fastapi import FastAPI
from fastapi.testclient import TestClient

_FAIXA = {
    "corte_id": "c1",
    "versao": "0123456789",
    "offset_sec": 90.0,
    "duracao_seg": 105.0,
    "quantidade": 52,
    "passo_seg": 105.0 / 52,
    "largura_quadro": 160,
    "altura_quadro": 90,
}


@pytest.fixture
def http(monkeypatch, tmp_path):
    sprite = tmp_path / "quadros_c1_0123456789.jpg"
    sprite.write_bytes(b"\xff\xd8jpeg")

    async def obter(corte_id):
        if corte_id != "c1":
            raise NaoEncontrado("Corte não encontrado")
        return _FAIXA

    async def caminho(corte_id, versao):
        if (corte_id, versao) != ("c1", "0123456789"):
            raise NaoEncontrado("Faixa de quadros não encontrada")
        return sprite

    monkeypatch.setattr(rota.servico, "obter_faixa_de_quadros", obter)
    monkeypatch.setattr(rota.servico, "caminho_da_imagem", caminho)
    app = FastAPI()
    registrar_tratadores(app)
    app.include_router(rota.router, prefix="/api/cortes")
    return TestClient(app)


def test_devolve_o_plano_da_faixa(http):
    resposta = http.get("/api/cortes/c1/faixa-de-quadros")

    assert resposta.status_code == 200
    assert resposta.json() == _FAIXA


def test_corte_inexistente_e_404(http):
    assert http.get("/api/cortes/outro/faixa-de-quadros").status_code == 404


def test_serve_o_sprite_com_cache_longo(http):
    # A versão está no caminho: o mesmo endereço nunca muda de conteúdo.
    resposta = http.get("/api/cortes/c1/faixa-de-quadros/0123456789.jpg")

    assert resposta.status_code == 200
    assert resposta.headers["content-type"] == "image/jpeg"
    assert "immutable" in resposta.headers["cache-control"]
    assert resposta.content == b"\xff\xd8jpeg"


def test_versao_desconhecida_e_404(http):
    assert http.get("/api/cortes/c1/faixa-de-quadros/ffffffffff.jpg").status_code == 404
