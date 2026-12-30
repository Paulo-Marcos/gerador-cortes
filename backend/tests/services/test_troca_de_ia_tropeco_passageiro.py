"""RN-90: um tropeço passageiro não gasta a assinatura da outra IA; só a suspensão troca."""

from __future__ import annotations

import pytest
from app.domain.compartilhado.ia_por_etapa import Etapa
from app.infrastructure import causa_da_falha, disjuntor_ia
from app.infrastructure.claude_cli_erros import ClaudeCliError
from app.services.canal import ia_por_etapa, troca_de_ia


@pytest.fixture(autouse=True)
def canal(tmp_path, monkeypatch):
    db = tmp_path / "settings.db"
    monkeypatch.setattr(ia_por_etapa, "_db_e_canal", lambda *_a: (db, "canal"))
    troca_de_ia.dispensar_avisos()
    yield
    troca_de_ia.dispensar_avisos()


@pytest.mark.asyncio
async def test_a_ia_sobrecarregada_e_nao_suspensa_falha_sem_chamar_a_outra():
    chamadas: list[str] = []
    sobrecarga = ClaudeCliError("overloaded", transient=True, causa=causa_da_falha.ERRO_DO_MODELO)

    async def gerar(ia: str) -> str:
        chamadas.append(ia)
        raise sobrecarga

    assert not disjuntor_ia.esta_suspensa("claude")
    with pytest.raises(ClaudeCliError) as falha:
        await ia_por_etapa.atender(Etapa.CENAS, None, gerar)

    assert falha.value is sobrecarga
    assert chamadas == ["claude"]
    assert troca_de_ia.avisos() == []
