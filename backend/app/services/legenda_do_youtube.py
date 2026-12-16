"""Baixar a legenda automática da live, sem o chat (D-1284).

Saiu de `IngestaoService._extrair_legenda` para que quem só precisa da legenda (os
trechos, que a baixam de novo quando a gravada não tem fala, RN-47) não espere o
chat replay, que pode levar até 30 min e eles não leem.

A saída do yt-dlp é lida para saber se o YouTube recusou com HTTP 429 (D-1286): a
pasta vazia sozinha não distingue "bloqueou" de "ainda não publicou".
"""

import asyncio
import subprocess
from pathlib import Path

from app.core.logging import operational_info
from app.core.process_runner import encerrar_arvore
from app.domain.projeto.legenda_ausente import foi_bloqueada
from app.infrastructure.ytdlp import argv_da_legenda

# Legenda não manda progresso: prazo do total. Ela já tolera falha (cai para o outro
# formato), então o prazo só troca "pendurado para sempre" por "seguiu sem ela".
_PRAZO_DA_LEGENDA_S = 300


async def baixar_legenda(url: str, subs_path: Path) -> bool:
    """Baixa a legenda em json3 (palavra a palavra) e vtt (com o offset da live).

    Um formato que falha ou passa do prazo não impede o outro; quem lê a pasta
    decide o que fazer com o que veio. Devolve se o YouTube respondeu 429.
    """
    bloqueada = False
    for sub_format in ("json3", "vtt"):
        saida = await _baixar_um_formato(
            argv_da_legenda(url, sub_format, str(subs_path / "sub")), sub_format
        )
        bloqueada = bloqueada or foi_bloqueada(saida)
    return bloqueada


async def _baixar_um_formato(cmd: list[str], sub_format: str) -> str:
    """A saída do yt-dlp (stdout e stderr juntos), vazia se passou do prazo."""
    try:
        processo = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
        )
    except NotImplementedError:
        return await _baixar_sem_event_loop(cmd, sub_format)
    saida = await esperar_o_yt_dlp(processo, _PRAZO_DA_LEGENDA_S)
    if saida is None:
        # D-753: segue para o outro formato, como numa falha comum.
        _avisar_prazo(sub_format)
        return ""
    return saida.decode("utf-8", errors="replace")


async def esperar_o_yt_dlp(processo: asyncio.subprocess.Process, prazo_s: float) -> bytes | None:
    """A saída do yt-dlp, ou `None` se passou do prazo; nos dois casos a árvore é encerrada.

    D-653: `communicate` e não `wait`. Com o cano aberto e ninguém lendo, o buffer do
    sistema enche e o yt-dlp PARA de escrever: fica pendurado para sempre, sem erro.
    D-1295: cancelada a ingestão, ele não pode seguir escrevendo na pasta, que pode já ser
    de uma ingestão recomeçada. Sempre pelo PID, nunca pelo nome.
    """
    try:
        saida, _ = await asyncio.wait_for(processo.communicate(), prazo_s)
    except asyncio.CancelledError:
        encerrar_arvore(processo.pid)
        raise
    except TimeoutError:
        await asyncio.to_thread(encerrar_arvore, processo.pid)
        return None
    return saida or b""


async def _baixar_sem_event_loop(cmd: list[str], sub_format: str) -> str:
    # Fallback quando o event loop não sabe abrir subprocesso (Selector).
    try:
        concluido = await asyncio.to_thread(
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
        return ""
    return (concluido.stdout or b"").decode("utf-8", errors="replace")


def _avisar_prazo(sub_format: str) -> None:
    operational_info(
        "INGESTAO", f"Legenda {sub_format} passou de {_PRAZO_DA_LEGENDA_S}s; seguindo sem ela."
    )
