"""A janela do short na API: em que bruto foi marcada e o que a troca dele fez (RN-73)."""

from pydantic import BaseModel
from pydantic.json_schema import SkipJsonSchema


class MarcadaNoBruto(BaseModel):
    """O bruto que a tela mostrava ao marcar. Ausente = o de agora."""

    bruto_da_janela: str | None = None


class AvisoDoTrecho(BaseModel):
    """RN-73: o que o operador precisa saber do short depois da troca do bruto.

    `fora_do_corte`: o trecho inteiro saiu do corte, e não há o que renderizar.
    `video_tem_removido`: o vídeo pronto ainda mostra fala que saiu do corte.
    `sem_registro`: o bruto anterior não dizia de que trechos saiu, e a janela ficou no
    segundo em que estava. Vale até o operador remarcar.
    `video_sem_registro`: pelo mesmo motivo, não se sabe se o vídeo pronto mostra fala
    removida. Vale até renderizar de novo.
    `previa_tem_removido`: o mesmo do vídeo, para a prévia do short ainda não renderizado.
    `capa_fora_do_video`: o quadro da capa é de um trecho que o vídeo pronto já não mostra.
    """

    fora_do_corte: bool
    video_tem_removido: bool
    sem_registro: bool
    video_sem_registro: bool
    previa_tem_removido: bool | SkipJsonSchema[None] = None
    capa_fora_do_video: bool | SkipJsonSchema[None] = None
