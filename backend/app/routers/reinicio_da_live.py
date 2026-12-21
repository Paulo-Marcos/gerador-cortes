"""Router: reiniciar a live em erro, pelo card (D-1308) ou todas de uma vez (D-1313).

Router próprio, como `corte_riscado`: `routers/projetos.py` está no teto da
catraca de tamanho (D-771).
"""

from dataclasses import asdict

from app.routers.projetos_schemas import DownloadsFalhadosResponse
from app.routers.resposta_api import RespostaApi
from app.services import reinicio_da_live
from fastapi import APIRouter

router = APIRouter()


class LiveReiniciadaResponse(RespostaApi):
    projeto_id: str
    etapa: str
    message: str


@router.post("/{projeto_id}/reiniciar", response_model=LiveReiniciadaResponse)
async def reiniciar_live(projeto_id: str):
    """Tira a live do erro pela etapa que falhou: análise, transcrição ou download."""
    return asdict(await reinicio_da_live.reiniciar_live(projeto_id))


@router.post("/reiniciar-downloads-falhados", response_model=DownloadsFalhadosResponse)
async def reiniciar_downloads_falhados():
    """Tira do erro toda live que falhou, cada uma pela etapa dela (D-1313)."""
    return asdict(await reinicio_da_live.reiniciar_falhadas())
