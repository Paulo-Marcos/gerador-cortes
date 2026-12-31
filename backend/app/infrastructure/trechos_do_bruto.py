"""O registro dos trechos com que o bruto foi cortado (D-1024).

O bruto sai de uma lista de trechos do vídeo original (os desvios e o arranjo do
corte naquele instante). O banco guarda só o estado de HOJE; se o operador edita
um desvio depois de renderizar, o `video.mp4` segue com os trechos de antes. Quem
precisa saber onde estão as emendas do vídeo (o boletim técnico) lê aqui as
durações de quando o bruto foi cortado, ao lado do próprio bruto.

Além das durações, o registro guarda onde cada trecho começa e termina na live
(D-1027): é com o último segundo de cada trecho que o boletim ACHA a emenda no
vídeo final, porque somar durações erra a posição em até 2 s.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.infrastructure.worker_queue import escrever_json_atomico


@dataclass(frozen=True)
class SincroniaAplicada:
    """O que o bruto corrigiu na imagem (RN-56 e RN-64), em tempo da live.

    - ``partes``: as ajustadas à mão, recortadas nos trechos do bruto.
    - ``webcam``: os trechos em que a correção automática da webcam entrou.
    - ``webcam_ms``: quanto ela andou em cada um deles, na mesma ordem. ``None`` no bruto de
      antes deste campo, que corrigia só o degrau do meio de cada trecho.
    """

    partes: list[dict[str, Any]]
    webcam: list[list[float]]
    webcam_ms: list[int] | None = None


def arquivo_do_registro(bruto: Path) -> Path:
    return bruto.with_name(f"{bruto.name}.trechos.json")


def gravar(
    bruto: Path,
    trechos: list[tuple[float, float]],
    audio_offset_ms: int = 0,
    sincronia: SincroniaAplicada | None = None,
    editados: list[tuple[float, float]] | None = None,
) -> None:
    """Guarda a duração de cada trecho, na ordem em que entraram no bruto, e a sincronia
    aplicada: a do corte pode mudar depois, e o arquivo segue com a de antes.

    `editados` são os trechos do corte antes do ajuste ao quadro (RN-81): é com eles que se
    sabe se a edição mudou desde então."""
    duracoes = [round(fim - inicio, 3) for inicio, fim in trechos]
    escrever_json_atomico(
        arquivo_do_registro(bruto),
        {
            "duracoes": duracoes,
            "trechos": _em_pares(trechos),
            **({"editados": _em_pares(editados)} if editados else {}),
            "audio_offset_ms": audio_offset_ms,
            **({"sincronia": asdict(sincronia)} if sincronia else {}),
        },
    )


def _em_pares(trechos: list[tuple[float, float]]) -> list[list[float]]:
    return [[round(inicio, 3), round(fim, 3)] for inicio, fim in trechos]


def gravado_em(bruto: Path) -> datetime | None:
    """Quando este bruto foi cortado, em UTC sem fuso (como no banco); `None` sem registro."""
    try:
        carimbo = arquivo_do_registro(bruto).stat().st_mtime
    except OSError:
        return None
    return datetime.fromtimestamp(carimbo, UTC).replace(tzinfo=None)


def ler(bruto: Path) -> list[float] | None:
    """As durações gravadas, ou `None` (bruto de antes do registro, ou registro ilegível)."""
    try:
        dados = json.loads(arquivo_do_registro(bruto).read_text(encoding="utf-8"))
        return [float(d) for d in dados["duracoes"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def ler_trechos(bruto: Path) -> list[tuple[float, float]] | None:
    """Início e fim de cada trecho na live, ou `None` (registro de antes da D-1027 ou ilegível)."""
    try:
        dados = json.loads(arquivo_do_registro(bruto).read_text(encoding="utf-8"))
        return [(float(i), float(f)) for i, f in dados["trechos"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def ler_editados(bruto: Path) -> list[tuple[float, float]] | None:
    """Os trechos do corte quando o bruto saiu. Sem o ajuste ao quadro, são os do arquivo."""
    try:
        dados = json.loads(arquivo_do_registro(bruto).read_text(encoding="utf-8"))
        return [(float(i), float(f)) for i, f in dados.get("editados") or dados["trechos"]]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def ler_audio_offset_ms(bruto: Path) -> int | None:
    """O ajuste de áudio com que o bruto saiu, ou `None` (registro anterior a ele ou ilegível)."""
    try:
        dados = json.loads(arquivo_do_registro(bruto).read_text(encoding="utf-8"))
        return int(dados["audio_offset_ms"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def ler_sincronia(bruto: Path) -> SincroniaAplicada | None:
    """O que foi corrigido na imagem, ou `None` (registro anterior à RN-64 ou ilegível)."""
    try:
        dados = json.loads(arquivo_do_registro(bruto).read_text(encoding="utf-8"))
        aplicada = dados["sincronia"]
        ms = aplicada.get("webcam_ms")
        return SincroniaAplicada(
            list(aplicada["partes"]),
            list(aplicada["webcam"]),
            None if ms is None else [int(m) for m in ms],
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None
