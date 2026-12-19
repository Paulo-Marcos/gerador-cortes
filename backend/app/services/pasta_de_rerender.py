"""A pasta temporária do bruto, `tmp_rerender_<job>_<sufixo>`: criar e recolher (D-1298).

Ela guarda os pedaços do vídeo enquanto o ffmpeg monta o bruto. Quem a apaga ao fim
do job é o worker (`video-renderer/worker/pasta_de_rerender.js`): o backend desiste de
esperar aos 10 minutos com o ffmpeg ainda cortando, e apagar aqui derrubaria um job em
andamento. Ao backend cabem as duas pontas que o worker não alcança: o pedido que não
chegou à fila e o que sobrou de um worker derrubado no meio.
"""

from __future__ import annotations

import logging
import shutil
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.core.channel_paths import projetos_dir

logger = logging.getLogger(__name__)

_PREFIXO = "tmp_rerender_"
_IDADE_MINIMA_DA_SOBRA_SEG = 24 * 60 * 60


@contextmanager
def pasta_de_rerender(corte_dir: Path, job_id: str) -> Iterator[Path]:
    """Cria a pasta para um pedido ao worker; se o pedido falhar antes da fila, a apaga.

    Fica DENTRO da pasta do corte (não no tempdir global, que é world-writable e tem
    nome previsível → colisão/TOCTOU entre jobs). `mkdtemp` garante nome imprevisível
    e criação atômica.
    """
    pasta = Path(tempfile.mkdtemp(prefix=f"{_PREFIXO}{job_id}_", dir=str(corte_dir)))
    try:
        yield pasta
    except BaseException:
        shutil.rmtree(pasta, ignore_errors=True)
        raise


def varrer_sobras_de_rerender() -> None:
    """Apaga as `tmp_rerender_*` com mais de 24 h que não são de um job ativo.

    Job ativo é o que ainda tem `req_` na fila: o worker só o remove quando o processo
    acaba, e refaz no boot o que foi interrompido, gravando na mesma pasta.
    """
    raiz = projetos_dir()
    ativas = tuple(
        f"{_PREFIXO}{req.stem.removeprefix('req_')}_"
        for req in (raiz / "fila_remotion").glob("req_*.json")
    )
    limite = time.time() - _IDADE_MINIMA_DA_SOBRA_SEG
    removidas = liberados = 0
    for pasta in raiz.glob(f"*/cortes/*/{_PREFIXO}*"):
        if pasta.name.startswith(ativas) or not pasta.is_dir():
            continue
        try:
            if pasta.stat().st_mtime > limite:
                continue
            tamanho = sum(f.stat().st_size for f in pasta.rglob("*") if f.is_file())
            shutil.rmtree(pasta)
        except OSError as erro:
            logger.warning("[Rerender] Não foi possível apagar %s: %s", pasta, erro)
            continue
        removidas += 1
        liberados += tamanho
    if removidas:
        # WARNING porque o log do app nasce desligado, e nele INFO não aparece.
        logger.warning(
            "[Rerender] %d pasta(s) tmp_rerender_* órfã(s) removida(s), %.1f MB liberados.",
            removidas,
            liberados / 1_000_000,
        )
