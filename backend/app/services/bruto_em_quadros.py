"""Os trechos com que o bruto é cortado: os da edição, em quadros inteiros da live (RN-81)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from app.core.logging import operational_info
from app.domain.compartilhado.tempo_da_live import Trecho
from app.domain.corte.quadros_inteiros import (
    ajustar_aos_quadros,
    pedir_sem_o_quadro_seguinte,
)
from app.infrastructure.grade_de_quadros import QuadroImprevisivel, ler_grade
from app.infrastructure.render.bruto_pipeline import RemendoDaWebcam
from app.infrastructure.render.imagem_adiantada import ImagemAdiantada


@dataclass(frozen=True)
class TrechosDoBruto:
    """Os mesmos trechos, para cada uso.

    - ``editados``: os do corte, como o operador os deixou (nunca reescritos).
    - ``cortados``: o que o arquivo mostra; é a conta de tudo o que lê o registro.
    - ``pedidos``: o que o ffmpeg recebe para sair o que está em ``cortados``.
    """

    editados: list[Trecho]
    cortados: list[Trecho]
    pedidos: list[Trecho]

    def levar_remendo(self, remendo: RemendoDaWebcam | None) -> RemendoDaWebcam | None:
        """O remendo planejado sobre os trechos editados, nas bordas em que o corte sai.

        A colagem que ia até a borda do trecho continua indo até ela: um quadro a menos
        piscaria sem o ajuste do operador (RN-64).
        """
        if remendo is None or not remendo.por_parte:
            return remendo
        por_parte = tuple(
            None if colagens is None else _levar_colagens(colagens, editado, cortado)
            for colagens, editado, cortado in zip(
                remendo.por_parte, self.editados, self.cortados, strict=True
            )
        )
        return replace(remendo, por_parte=por_parte)


async def preparar_trechos(corte_id: str, video: Path, editados: list[Trecho]) -> TrechosDoBruto:
    """Sem saber onde caem os quadros da live, o bruto sai com as bordas da edição, como antes."""
    try:
        grade = await ler_grade(video)
    except QuadroImprevisivel as motivo:
        operational_info("BRUTO", f"corte {corte_id[:8]} cortado sem ajuste de quadro: {motivo}")
        return TrechosDoBruto(editados, editados, editados)
    cortados = ajustar_aos_quadros(editados, grade)
    return TrechosDoBruto(editados, cortados, pedir_sem_o_quadro_seguinte(cortados))


def _levar_colagens(
    colagens: tuple[ImagemAdiantada, ...], editado: Trecho, cortado: Trecho
) -> tuple[ImagemAdiantada, ...]:
    levadas = (
        replace(
            colagem,
            inicio_seg=cortado[0]
            if colagem.inicio_seg <= editado[0]
            else max(colagem.inicio_seg, cortado[0]),
            fim_seg=cortado[1]
            if colagem.fim_seg >= editado[1]
            else min(colagem.fim_seg, cortado[1]),
        )
        for colagem in colagens
    )
    return tuple(c for c in levadas if c.fim_seg > c.inicio_seg)
