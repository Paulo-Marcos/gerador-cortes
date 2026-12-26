"""RN-70: recusado o mais novo, o vídeo de prova muda a cada dia e a fila sempre anda."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from app.services import curvas_de_retencao as svc

from tests.services.test_curvas_de_retencao_ordem import (  # noqa: F401
    AGORA,
    VIDEOS,
    banco,
    youtube,
)


@pytest.mark.asyncio
async def test_o_mais_novo_e_os_mais_antigos_recusados_nao_travam_a_fila(banco, youtube):  # noqa: F811
    youtube.recusar = {"v000", *(f"v{VIDEOS - i:03d}" for i in range(1, 5))}
    dias: list[datetime] = [AGORA + timedelta(days=d) for d in range(10)]
    aceitas = [await svc.buscar_as_que_faltam(dia) for dia in dias]
    assert sum(aceitas) == VIDEOS - len(youtube.recusar)
