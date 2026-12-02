"""Estado em memória do progresso de renderização final por corte."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Literal

RenderState = Literal["idle", "waiting", "running", "done", "parcial", "error", "cancelled"]

# D-1262: em voo é quem já foi disparado e não terminou, esperando a vez ou rodando.
EM_VOO: frozenset[str] = frozenset({"waiting", "running"})


@dataclass
class RenderProgress:
    state: RenderState
    progress: int
    stage: str
    started_at: float | None = None
    updated_at: float | None = None
    error: str = ""

    def to_dict(self) -> dict:
        now = time.time()
        elapsed = 0.0
        if self.started_at:
            elapsed = max(0.0, now - self.started_at)
        return {
            "state": self.state,
            "progress": self.progress,
            "stage": self.stage,
            # D-1262: `running` diz "em voo", como sempre disse para o editor, que segue
            # lendo o progresso e travando o botão enquanto o render espera a vez.
            "running": self.state in EM_VOO,
            "elapsed_seconds": round(elapsed, 1),
            "error": self.error,
        }


class RenderProgressStore:
    _progress: dict[str, RenderProgress] = {}

    @classmethod
    def start(cls, corte_id: str, stage: str = "Iniciando render final") -> None:
        now = time.time()
        cls._progress[corte_id] = RenderProgress(
            state="running",
            progress=1,
            stage=stage,
            started_at=now,
            updated_at=now,
        )

    @classmethod
    def esperar(cls, corte_id: str, motivo: str) -> None:
        """O render disparado ainda não começou: espera a vaga, a RAM ou o "Retomar" (D-1262).

        Estado próprio, não `running`: a fila global publica a espera como
        "aguardando", e a gaveta põe o render em "Esperando", não em "Agora"
        (DIRECAO §7.11). O relógio segue o do disparo.
        """
        current = cls._progress.get(corte_id)
        now = time.time()
        cls._progress[corte_id] = RenderProgress(
            state="waiting",
            progress=current.progress if current else 0,
            stage=motivo,
            started_at=current.started_at if current else now,
            updated_at=now,
        )

    @classmethod
    def update(cls, corte_id: str, progress: int, stage: str) -> None:
        current = cls._progress.get(corte_id)
        now = time.time()
        if current is None or current.state not in EM_VOO:
            current = RenderProgress(
                state="running",
                progress=0,
                stage=stage,
                started_at=now,
            )

        # D-1262: o primeiro avanço depois da espera é o render começando.
        current.state = "running"
        current.progress = max(current.progress, min(99, progress))
        current.stage = stage
        current.updated_at = now
        cls._progress[corte_id] = current

    @classmethod
    def done(cls, corte_id: str, stage: str = "Render final concluído") -> None:
        current = cls._progress.get(corte_id)
        now = time.time()
        cls._progress[corte_id] = RenderProgress(
            state="done",
            progress=100,
            stage=stage,
            started_at=current.started_at if current else now,
            updated_at=now,
        )

    @classmethod
    def parcial(cls, corte_id: str, stage: str) -> None:
        """Desfecho do render que parou antes do vídeo final, como pedido (D-1057).

        Estado próprio, não `done`: `done` leva a tela à Revisão, e aqui o
        `video.mp4` não foi refeito.
        """
        current = cls._progress.get(corte_id)
        now = time.time()
        cls._progress[corte_id] = RenderProgress(
            state="parcial",
            progress=100,
            stage=stage,
            started_at=current.started_at if current else now,
            updated_at=now,
        )

    @classmethod
    def error(cls, corte_id: str, error: str) -> None:
        current = cls._progress.get(corte_id)
        now = time.time()
        cls._progress[corte_id] = RenderProgress(
            state="error",
            progress=current.progress if current else 0,
            stage="Render final falhou",
            started_at=current.started_at if current else now,
            updated_at=now,
            error=error,
        )

    @classmethod
    def cancelled(cls, corte_id: str, stage: str = "Render final cancelado") -> None:
        """Desfecho de quem foi interrompido pelo operador (D-426).

        Estado próprio, não `error`: a fila precisa distinguir "eu mandei
        parar" de "quebrou" — senão todo cancelamento vira alarme vermelho.
        """
        current = cls._progress.get(corte_id)
        now = time.time()
        cls._progress[corte_id] = RenderProgress(
            state="cancelled",
            progress=current.progress if current else 0,
            stage=stage,
            started_at=current.started_at if current else now,
            updated_at=now,
        )

    @classmethod
    def is_running(cls, corte_id: str) -> bool:
        """Se o corte tem render em voo: rodando ou esperando a vez (D-1262).

        É o que recusa o segundo disparo e o risco do corte; esperar não libera nenhum dos dois.
        """
        current = cls._progress.get(corte_id)
        return current is not None and current.state in EM_VOO

    @classmethod
    def todos(cls) -> dict[str, RenderProgress]:
        """Cópia do progresso de todos os cortes conhecidos (D-417: fila global)."""
        return dict(cls._progress)

    @classmethod
    def get(cls, corte_id: str) -> RenderProgress:
        return cls._progress.get(corte_id) or RenderProgress(
            state="idle",
            progress=0,
            stage="Aguardando render final",
        )
