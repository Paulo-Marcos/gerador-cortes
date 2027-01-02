"""Uma frase dita na live, com número: é por ele que a IA aponta um pedaço (RN-93)."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.compartilhado.time_convert import seg_to_hms_short


@dataclass(frozen=True)
class Fala:
    numero: int
    # Em segundos da live.
    inicio_seg: float
    fim_seg: float
    texto: str

    @property
    def duracao_seg(self) -> float:
        return self.fim_seg - self.inicio_seg

    @property
    def linha(self) -> str:
        """A fala como a IA a lê: a duração deixa somar o vídeo sem fazer conta de relógio."""
        tempo = seg_to_hms_short(self.inicio_seg)
        return f"[{self.numero}] ({tempo}, {self.duracao_seg:.0f}s) {self.texto}"
