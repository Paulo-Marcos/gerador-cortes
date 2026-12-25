"""RN-67: um envio por vez, e o que ficou no meio espera o operador conferir.

O YouTube e o Instagram não desfazem um envio. Repetir sem saber como o anterior acabou é
publicar em dobro, e só o operador, olhando o canal, sabe a resposta.
"""

from __future__ import annotations

from app.domain.compartilhado.erros import PedidoInvalido, ServicoExternoFalhou

JA_SUBINDO = "Este vídeo já está subindo. Espere terminar; ele não foi enviado de novo."
JA_NO_AR = "Este vídeo acabou de ser publicado por outro caminho. Ele não foi enviado de novo."
CORTE_INTERROMPIDO = (
    "O envio deste corte ao YouTube foi interrompido, e o vídeo pode ter chegado lá. "
    'Confira no YouTube: se estiver, use "Informar a URL publicada"; se não, "Liberar publicação".'
)
ITEM_INTERROMPIDO = (
    "O envio deste vídeo foi interrompido, e ele pode já estar no ar. Confira no perfil e "
    "resolva na Fila: confirme que saiu, ou dispense para enviar de novo."
)


class EnvioNaoLiberado(PedidoInvalido):
    """Outro envio deste vídeo está em andamento, ou parou no meio e ninguém conferiu."""

    codigo = "envio_nao_liberado"


class EnvioIncerto(ServicoExternoFalhou):
    """A conexão caiu depois de o vídeo começar a subir: ele pode ter chegado, ou não."""

    def __init__(self, rede: str, causa: object) -> None:
        super().__init__(
            f"A conexão caiu durante o envio, e o {rede} pode ter recebido o vídeo. "
            f"Confira lá antes de enviar de novo. ({causa})"
        )
