"""As IAs da cadeia de mentira, que também respondem ao pedido do mapa de assuntos (RN-75)."""

from __future__ import annotations

import json
import re
import threading

from app.infrastructure import causa_da_falha
from app.models import Projeto, StatusProjeto

from tests.services.cadeia_de_mentira import ESPERA_SEG, IasDeMentira, falas

_ULTIMO_BLOCO = re.compile(r'"ultimo_bloco": (\d+)')


class IasComMapa(IasDeMentira):
    def __init__(self) -> None:
        super().__init__()
        # Os prompts do mapa, à parte de `chamadas`: (ia, prompt).
        self.pedidos_de_mapa: list[tuple[str, str]] = []
        self.sem_mapa: dict[str, str] = {}
        self.assuntos: list[dict] = [
            {"bloco": 0, "titulo": "Abertura"},
            {"bloco": 12, "titulo": "O voto", "resumo": "Por que votou.", "tema_sugerido": "votos"},
        ]
        self.mapa_preso = False
        self.soltar_o_mapa = threading.Event()

    def ias_do_mapa(self) -> list[str]:
        return [ia for ia, _ in self.pedidos_de_mapa]

    def responder(self, ia: str, prompt: str) -> dict:
        fim = _ULTIMO_BLOCO.search(prompt)
        if fim is None:
            return super().responder(ia, prompt)
        self.pedidos_de_mapa.append((ia, prompt))
        if self.mapa_preso:
            self.soltar_o_mapa.wait(ESPERA_SEG)
        if ia in self.sem_mapa:
            raise causa_da_falha.ErroDoCli(self.sem_mapa[ia], causa=causa_da_falha.SEM_LOGIN)
        return self.resposta_do_mapa(prompt, int(fim[1]))

    def resposta_do_mapa(self, _prompt: str, ultimo_bloco: int) -> dict:
        return {"assuntos": self.assuntos, "ultimo_bloco": ultimo_bloco}


def live_pronta(projeto_id: str = "live-antiga", **campos) -> Projeto:
    """A live transcrita que nunca pediu a cadeia: as de antes do mapa."""
    dados = {
        "youtube_url": "https://www.youtube.com/watch?v=pVpYFXQS5Gk",
        "titulo_live": "Live de teste",
        "status": StatusProjeto.ANALISADO,
        "transcricao_raw": json.dumps(falas()),
        "duracao_segundos": 900,
        **campos,
    }
    return Projeto(id=projeto_id, **dados)
