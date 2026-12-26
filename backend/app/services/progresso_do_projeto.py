"""O canal de progresso de cada live, que a tela assina pelo WebSocket (D-656).

Morava dentro da ingestão. Saiu quando a transcrição no computador (D-1286), que
roda também depois da ingestão (Refazer transcrição, trechos), passou a publicar
no mesmo canal: a tela mostra a barra "Transcrevendo" sem saber quem a abriu.
"""

import asyncio


class CanalDeProgresso:
    """Um publicador, N ouvintes (D-656).

    Antes havia UMA fila por projeto, e quem lia consumia o item: com duas abas
    abertas no mesmo download, cada atualização chegava só numa delas — a outra
    via a barra andar aos pulos ou parar. Fila é entrega única por natureza; o
    que esta tela quer é transmissão.

    Quem chega no meio recebe o último estado na hora, em vez de esperar a
    próxima atualização para saber que existe um download rolando.
    """

    def __init__(self) -> None:
        self._ouvintes: list[asyncio.Queue] = []
        self._ultimo: dict | None = None

    @property
    def ultimo(self) -> dict | None:
        return self._ultimo

    def inscrever(self) -> asyncio.Queue:
        fila: asyncio.Queue = asyncio.Queue()
        if self._ultimo is not None:
            fila.put_nowait(self._ultimo)
        self._ouvintes.append(fila)
        return fila

    def cancelar_inscricao(self, fila: asyncio.Queue) -> None:
        if fila in self._ouvintes:
            self._ouvintes.remove(fila)

    def put_nowait(self, update: dict) -> None:
        self._ultimo = update
        for fila in list(self._ouvintes):
            fila.put_nowait(update)

    async def put(self, update: dict) -> None:
        """Mesma assinatura da `asyncio.Queue` — quem publica não muda."""
        self.put_nowait(update)


_canais: dict[str, CanalDeProgresso] = {}


def abrir(projeto_id: str) -> CanalDeProgresso:
    canal = CanalDeProgresso()
    _canais[projeto_id] = canal
    return canal


def fechar(projeto_id: str, canal: CanalDeProgresso) -> None:
    """Tira o canal do registro, se ainda for ele: outro trabalho pode ter aberto o seu."""
    if _canais.get(projeto_id) is canal:
        del _canais[projeto_id]


def do_projeto(projeto_id: str) -> CanalDeProgresso | None:
    return _canais.get(projeto_id)


def ultimo_do_projeto(projeto_id: str) -> dict:
    """O que a barra diz agora, para a tela que não assina o canal; vazio se nada roda."""
    canal = do_projeto(projeto_id)
    return (canal.ultimo if canal else None) or {}
