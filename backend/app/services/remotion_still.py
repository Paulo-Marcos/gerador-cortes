"""Roda os geradores de `remotion still`: capa do TikTok e os dois palcos.

Duas coisas valem para os três, e moram aqui.

**O pacote.** Empacotar o entry (webpack) custa muito mais que tirar a imagem, e
o cache do próprio webpack só alivia: o CLI do Remotion guarda o de um entry por
vez, e empacotar outro devolve a conta cheia. Por isso o gerador recebe a pasta
de um pacote já montado, uma por versão do renderer (D-963); se ela falta, um
node por vez a monta e os outros esperam. A fila vale dentro deste processo; entre
processos, o gerador publica o pacote sem trocar o de quem terminou antes.

**O Chrome mudo.** O gerador só se repete quando o Chrome não atendeu.

O `remotion still` espera o Chrome por 25 s fixos. Com a máquina ocupada (bundle
e overlays de um render, ou o portão de testes em paralelo), o Chrome passa
disso: falha de carga, não de layout. Começou no palco (D-942) e se repetiu na
capa do TikTok (D-949). Outra falha não se repete: é de layout ou de ambiente, e
a segunda tentativa daria o mesmo.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from app.core import process_runner
from app.core.por_loop import PorLoop
from app.services.render.pipeline_render_helpers import fingerprint_do_bundle_async

logger = logging.getLogger(__name__)

_RENDERER_DIR = Path(__file__).resolve().parents[3] / "video-renderer"

# O que o `remotion still` escreve quando o Chrome não atende em 25 s.
CHROME_NAO_ATENDEU = "while trying to connect to the browser"
TENTATIVAS_COM_CHROME_MUDO = 3
ESPERA_ENTRE_TENTATIVAS_SEG = 5

# Dentro do pacote montado enquanto o canal ou o código trocava.
_MARCA_DE_DUVIDOSO = "montado-durante-uma-troca.txt"

# Pasta dos pacotes → a vez de empacotar nela. Entries diferentes não esperam um
# pelo outro. Um dicionário por event loop, porque o lock se prende ao loop (D-700).
_vezes_de_empacotar: PorLoop[dict[Path, asyncio.Lock]] = PorLoop(dict)


async def rodar_gerador(
    argumentos: list[str],
    *,
    cwd: Path,
    timeout: float,
    tentativas: int | None = None,
    espera_seg: float | None = None,
) -> tuple[int, str]:
    """Devolve `(returncode, saida)`; timeout vira código -1 (D-750)."""
    tentativas = TENTATIVAS_COM_CHROME_MUDO if tentativas is None else tentativas
    espera_seg = ESPERA_ENTRE_TENTATIVAS_SEG if espera_seg is None else espera_seg
    for tentativa in range(1, tentativas + 1):
        try:
            resultado = await process_runner.rodar(argumentos, cwd=cwd, timeout=timeout)
        except process_runner.ProcessoEstourouOTempo as exc:
            # Timeout cai no caminho de falha visível de sempre (D-750).
            return -1, str(exc)
        chrome_mudo = CHROME_NAO_ATENDEU in resultado.saida
        if resultado.returncode == 0 or not chrome_mudo:
            break
        if tentativa < tentativas:
            logger.warning(
                "%s: o Chrome nao atendeu (tentativa %d de %d); tentando de novo",
                Path(argumentos[1]).name,
                tentativa,
                tentativas,
            )
            await asyncio.sleep(espera_seg)
    return resultado.returncode, resultado.saida


async def pacote_da_versao_atual(pasta: str) -> Path:
    """O pacote de `pasta` para a versão atual do renderer (D-963).

    A versão é a impressão digital dos overlays: `src/`, as dependências, o
    `remotion.config.ts` e o que o canal materializa (`public/` e o tema, D-190).
    Mudou qualquer um, muda a pasta, e o gerador monta um pacote novo.
    """
    return _RENDERER_DIR / pasta / await fingerprint_do_bundle_async(_RENDERER_DIR)


async def rodar_do_pacote(
    argumentos: list[str],
    *,
    achar_pacote: Callable[[], Awaitable[Path]],
    cwd: Path,
    timeout: float,
    timeout_empacotando: float,
    tentativas: int | None = None,
    espera_seg: float | None = None,
) -> tuple[int, str]:
    """`rodar_gerador` com a pasta do pacote no fim dos argumentos (D-963).

    `achar_pacote` devolve a pasta da versão ATUAL do renderer. Pedidos
    simultâneos sem pacote pronto: o primeiro monta, os outros esperam e saem
    direto para o still. Quem esperou pergunta a versão de novo: o canal pode ter
    trocado enquanto isso.
    """

    async def _rodar(pacote: Path, prazo: float) -> tuple[int, str]:
        return await rodar_gerador(
            [*argumentos, str(pacote)],
            cwd=cwd,
            timeout=prazo,
            tentativas=tentativas,
            espera_seg=espera_seg,
        )

    pacote = _sem_os_duvidosos(await achar_pacote())
    if _pronto(pacote):
        return await _rodar(pacote, timeout)
    async with _vezes_de_empacotar.obter().setdefault(pacote.parent, asyncio.Lock()):
        versao = await achar_pacote()
        pacote = _sem_os_duvidosos(versao)
        if not _pronto(pacote):
            resultado = await _rodar(pacote, timeout_empacotando)
            if _pronto(pacote) and await achar_pacote() != versao:
                (pacote / _MARCA_DE_DUVIDOSO).touch()
            return resultado
    return await _rodar(pacote, timeout)


def _pronto(pacote: Path) -> bool:
    return (pacote / "index.html").exists()


def _sem_os_duvidosos(pacote: Path) -> Path:
    """A pasta que vale para esta versão, pulando as montadas durante uma troca.

    O nome da pasta é a versão de ANTES do webpack ler os arquivos. Se o canal ou
    o código mudou no meio, o conteúdo pode ser o da versão nova sob o nome da
    velha, e voltar ao canal anterior acharia o tema errado. A pasta só recebe uma
    marca, e a próxima montagem vai para outra: apagá-la derrubaria um still que
    já a estivesse lendo. O gerador a apaga depois, com os pacotes antigos.
    """
    while (pacote / _MARCA_DE_DUVIDOSO).exists():
        pacote = pacote.with_name(f"{pacote.name}-r")
    return pacote
