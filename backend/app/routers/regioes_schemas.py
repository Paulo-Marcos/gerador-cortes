"""O que a API conta sobre as regiões de layout do corte (RN-72)."""

from pydantic import BaseModel


class AvisoDasRegioes(BaseModel):
    """RN-72: o que a última troca do bruto fez com as regiões de layout.

    `sem_registro`: o bruto anterior não dizia de que trechos saiu, e as regiões ficaram
    no segundo em que estavam.
    """

    sumiram: int
    encolheram: int
    sem_registro: bool
