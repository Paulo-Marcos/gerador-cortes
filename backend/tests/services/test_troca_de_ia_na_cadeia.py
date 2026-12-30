"""RN-90 na análise automática da live: o banco, a API e a fila de verdade, CLIs de mentira."""

from __future__ import annotations

import pytest
from app import database
from app.models import Corte
from app.services.canal import ia_por_etapa, troca_de_ia
from sqlalchemy import select

from tests.services.cadeia_de_mentira import cliente
from tests.services.test_ia_por_etapa_na_cadeia import _colar_a_url, banco, ias  # noqa: F401


@pytest.fixture(autouse=True)
def sem_avisos():
    troca_de_ia.dispensar_avisos()
    yield
    troca_de_ia.dispensar_avisos()


@pytest.mark.asyncio
async def test_so_com_uma_ia_e_ela_fora_a_outra_analisa_e_assina(banco, ias):  # noqa: F811
    ia_por_etapa.definir({"analise": "claude"})
    ias.quebradas["claude"] = "Faça login"

    live, cadeia = await _colar_a_url()

    assert ias.analises() == ["claude", "gemini"]
    assert [(e["etapa"], e["situacao"]) for e in cadeia["etapas"]] == [
        ("gemini", "feita"),
        ("trechos", "feita"),
    ]
    assert not cadeia["pode_repetir"]
    cortes = await banco.cortes(live)
    assert cortes and {c["ias"] for c in cortes.values()} == {"gemini"}
    assert {ia for ia, _corte in ias.trechos()} == {"gemini"}, "os trechos seguem quem propôs"
    assert "o Gemini fez: Análise da live" in troca_de_ia.avisos()[0]


@pytest.mark.asyncio
async def test_com_as_duas_a_que_responde_nao_roda_de_novo(banco, ias):  # noqa: F811
    ias.quebradas["claude"] = "Faça login"

    _live, cadeia = await _colar_a_url()

    assert ias.analises() == ["claude", "gemini"]
    assert cadeia["etapas"][0]["situacao"] == "falhou", "a que falhou continua à vista"


@pytest.mark.asyncio
async def test_a_rota_diz_quem_atendeu(banco, ias):  # noqa: F811
    live, _cadeia = await _colar_a_url()
    async with database.AsyncSessionLocal() as db:
        corte = await db.scalar(select(Corte.id).where(Corte.projeto_id == live))
    ias.quebradas["claude"] = "Faça login"

    async with cliente() as http:
        rota = f"/api/claude/corte/{corte}/gerar-trechos"
        sozinho = await http.post(rota)
        pelo_nome = await http.post(rota, params={"provider": "claude"})

    assert sozinho.json()["provider"] == "gemini"
    assert pelo_nome.status_code == 500 and "Faça login" in pelo_nome.text
