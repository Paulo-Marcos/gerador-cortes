"""RN-71: a descrição do vídeo montado sai com as lives de origem."""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import shutil

import pytest
from app.models import Corte, MetadadoCorte
from app.routers import metadados as rota_metadados
from app.services import creditos_da_descricao
from app.services.metadados import MetadadosService
from sqlalchemy import update

from tests.routers.test_gerar_o_video_da_montagem import (
    _OUTRO,
    _cortes,
    _gerar,
    _tela_pequena,
    api,
    cliente,
    live_pronta,
    raiz,
    sessoes,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg"),
]

_DA_IA = {"sinopse": "O corpo.", "hashtags": ["filosofia"]}


@pytest.fixture
def rotas(cliente, monkeypatch):
    cliente._transport.app.include_router(rota_metadados.router, prefix="/api/metadados")
    monkeypatch.setattr(creditos_da_descricao, "CREDITOS_TEMPLATE", "\nApoie: {link_live}\n")
    return cliente


async def _ler(cliente, corte_id: str) -> dict:
    return (await cliente.get(f"/api/metadados/corte/{corte_id}")).json()


@pytest.mark.asyncio
async def test_a_descricao_credita_as_lives_mesmo_a_que_saiu_do_app(rotas, sessoes):
    (corte,) = await _cortes(sessoes, await _gerar(rotas))
    assert (await rotas.delete("/api/projetos/p2")).status_code == 200
    assert (await _ler(rotas, corte.id))["lives_sem_credito"] == []

    await MetadadosService.importar_resultado_meta(corte.id, _DA_IA)
    lido = await _ler(rotas, corte.id)
    texto = lido["descricao_youtube"]
    assert texto.startswith("O corpo.\n\n") and texto.endswith("\n\n#filosofia")
    assert texto.index("&t=30s") < texto.index(f"v={_OUTRO}&t=5s")
    assert (lido["lives_sem_credito"], lido["link_live_com_timestamp"]) == ([], "")


@pytest.mark.asyncio
async def test_o_texto_do_operador_fica_e_a_tela_diz_o_que_falta(rotas, sessoes):
    (corte,) = await _cortes(sessoes, await _gerar(rotas))
    async with sessoes() as db, db.begin():
        db.add(MetadadoCorte(id="m1", corte_id=corte.id, descricao_youtube="Escrevi à mão."))
    await MetadadosService.importar_resultado_meta(corte.id, _DA_IA)
    lido = await _ler(rotas, corte.id)
    assert lido["descricao_youtube"] == "Escrevi à mão."
    assert len(lido["lives_sem_credito"]) == 2

    # Creditada à mão, ela sai da lista.
    corpo = {"descricao_youtube": f"Escrevi à mão. https://youtu.be/{_OUTRO}"}
    assert (await rotas.patch(f"/api/metadados/corte/{corte.id}", json=corpo)).status_code == 200
    assert len((await _ler(rotas, corte.id))["lives_sem_credito"]) == 1


@pytest.mark.asyncio
async def test_a_descricao_inteira_cabe_no_limite_do_youtube(rotas, sessoes):
    (corte,) = await _cortes(sessoes, await _gerar(rotas))
    sinopse = "é" * 2450
    await MetadadosService.importar_resultado_meta(corte.id, {**_DA_IA, "sinopse": sinopse})
    lido = await _ler(rotas, corte.id)
    texto = lido["descricao_youtube"]
    assert len(texto.encode()) <= 5000
    assert texto.startswith(sinopse) and texto.endswith("#filosofia")
    # Uma live ficou de fora: o espaço dos outros blocos entrou na conta, e a tela diz qual.
    assert len(lido["lives_sem_credito"]) == 1


@pytest.mark.asyncio
async def test_o_corte_encurtado_credita_so_as_lives_que_estao_nele(rotas, sessoes):
    (corte,) = await _cortes(sessoes, await _gerar(rotas))
    async with sessoes() as db, db.begin():
        # A segunda passagem começa aos 4 s do vídeo.
        await db.execute(update(Corte).where(Corte.id == corte.id).values(fim_seg=3.0))
    await MetadadosService.importar_resultado_meta(corte.id, _DA_IA)
    lido = await _ler(rotas, corte.id)
    assert "&t=30s" in lido["descricao_youtube"] and _OUTRO not in lido["descricao_youtube"]
    assert lido["lives_sem_credito"] == []


@pytest.mark.asyncio
async def test_o_corte_de_uma_live_continua_como_era(rotas, sessoes):
    async with sessoes() as db, db.begin():
        db.add(Corte(id="c9", projeto_id="p2", numero=1, inicio_seg=7.0, fim_seg=9.0))
    await MetadadosService.importar_resultado_meta("c9", _DA_IA)
    lido = await _ler(rotas, "c9")
    assert f"\nApoie: https://youtu.be/{_OUTRO}?t=7\n" in lido["descricao_youtube"]
    assert "lives_sem_credito" not in lido
