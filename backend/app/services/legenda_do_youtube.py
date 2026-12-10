"""Baixar a legenda automática da live, sem o chat (D-1284).

Saiu de `IngestaoService._extrair_legenda` para que quem só precisa da legenda (os
trechos, que a baixam de novo quando a gravada não tem fala, RN-47) não espere o
chat replay, que pode levar até 30 min e eles não leem.
"""

import asyncio
import subprocess
from pathlib import Path

from app.core.logging import operational_info
from app.core.process_runner import encerrar_arvore
from app.infrastructure.ytdlp import argv_da_legenda

# Legenda não manda progresso: prazo do total. Ela já tolera falha (cai para o outro
# formato), então o prazo só troca "pendurado para sempre" por "seguiu sem ela".
_PRAZO_DA_LEGENDA_S = 300


async def baixar_legenda(url: str, subs_path: Path) -> None:
    """Baixa a legenda em json3 (palavra a palavra) e vtt (com o offset da live).

    Um formato que falha ou passa do prazo não impede o outro; quem lê a pasta
    decide o que fazer com o que veio.
    """
    for sub_format in ("json3", "vtt"):
        await _baixar_um_formato(
            argv_da_legenda(url, sub_format, str(subs_path / "sub")), sub_format
        )


async def _baixar_um_formato(cmd: list[str], sub_format: str) -> None:
    try:
        processo = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
        )
    except NotImplementedError:
        await _baixar_sem_event_loop(cmd, sub_format)
        return
    # D-653: `communicate` e não `wait`. Com o cano aberto e ninguém lendo, o
    # buffer do sistema enche e o yt-dlp PARA de escrever — fica pendurado para
    # sempre, sem erro nenhum para mostrar.
    try:
        await asyncio.wait_for(processo.communicate(), _PRAZO_DA_LEGENDA_S)
    except TimeoutError:
        # D-753: segue para o outro formato, como numa falha comum.
        await asyncio.to_thread(encerrar_arvore, processo.pid)
        _avisar_prazo(sub_format)


async def _baixar_sem_event_loop(cmd: list[str], sub_format: str) -> None:
    # Fallback quando o event loop não sabe abrir subprocesso (Selector).
    try:
        await asyncio.to_thread(
            lambda: subprocess.run(  # noqa: S603 — comando montado por nós
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=_PRAZO_DA_LEGENDA_S,
                check=False,
            )
        )
    except subprocess.TimeoutExpired:
        _avisar_prazo(sub_format)


def _avisar_prazo(sub_format: str) -> None:
    operational_info(
        "INGESTAO", f"Legenda {sub_format} passou de {_PRAZO_DA_LEGENDA_S}s; seguindo sem ela."
    )
