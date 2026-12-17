"""A faxina do cache nos perfis do navegador do robô (D-1297).

O que é cache e o que é sessão está em `domain/publicacao/cache_do_perfil.py`.
Aqui fica o braço: medir, confirmar que o navegador do perfil está FECHADO,
esvaziar as pastas de cache e contar o antes e o depois.

## Quando roda

- Ao ABRIR o navegador do robô (`janela_do_robo.abrir_escondido`): é o único
  momento em que o perfil está garantidamente fechado, porque o robô está
  prestes a abri-lo. O Chrome do robô fica de pé depois da automação (é ele que
  guarda a aba para o operador revisar), então "ao encerrar" quase nunca acha o
  perfil fechado.
- No fim do lote, quando a faxina das abas fechou a última e o navegador saiu
  (`abas_do_robo`).
- No boot do backend, em fundo, para todos os perfis fechados de todos os canais.

## Por que se recusa com o perfil aberto

Apagar o cache por baixo de um Chrome vivo corrompe o índice dele, e o Chrome
reage descartando mais do que o cache. "Fechado" exige duas provas: nenhum
processo com este `--user-data-dir` e o `lockfile` do perfil livre. Não dar
para saber (psutil ausente, sem permissão) vale como aberto.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from app.core import channel_paths
from app.domain.publicacao.cache_do_perfil import (
    e_pasta_de_cache,
    e_pasta_de_perfil,
    e_raiz_do_chromium,
    tamanho_legivel,
)
from app.domain.publicacao.tiktok_studio import mesma_pasta, perfil_na_linha_de_comando

logger = logging.getLogger(__name__)

# `medido`: o relatório sem apagar nada (`simular=True`).
Situacao = Literal["limpo", "medido", "aberto", "desconhecido"]

# O Windows segura este arquivo aberto, sem compartilhar a escrita, enquanto o
# Chrome vive (e o apaga ao sair); no Linux o sinal é o link `SingletonLock`.
_TRAVA_DO_WINDOWS = "lockfile"
_TRAVA_DO_LINUX = "SingletonLock"

# Quanto o fim do lote espera o navegador sair depois de fechar a última aba.
_ESPERA_PELO_FECHAMENTO = 10.0

# Quantas pastas maiores o relatório mostra por perfil.
_MAIORES_NO_RELATORIO = 4

_TRAVAS: dict[str, threading.Lock] = {}
_TRAVA_DAS_TRAVAS = threading.Lock()


@dataclass(frozen=True)
class Medida:
    """Tamanho do cache e, na medida completa, do perfil e das pastas que mais pesam.

    `total` é `None` na medida rápida: na abertura do navegador, percorrer os
    gigabytes do IndexedDB atrasaria a publicação só para escrever um log.
    """

    cache: int
    total: int | None = None
    maiores: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class Resultado:
    perfil: Path
    situacao: Situacao
    antes: Medida | None = None
    depois: Medida | None = None
    nao_apagados: list[str] = field(default_factory=list)


def _trava(perfil: Path) -> threading.Lock:
    chave = str(perfil).casefold()
    with _TRAVA_DAS_TRAVAS:
        return _TRAVAS.setdefault(chave, threading.Lock())


def _nomes(pasta: Path) -> list[str]:
    try:
        return [filho.name for filho in pasta.iterdir()]
    except OSError:
        return []


def _e_link(caminho: Path) -> bool:
    """Link ou junção: a faxina nunca segue um, para não sair do perfil."""
    return caminho.is_symlink() or bool(getattr(caminho, "is_junction", lambda: False)())


def estrutura_reconhecida(perfil: Path) -> bool:
    """A pasta é a raiz de um perfil do Chrome/Edge (tem o `Local State`)?"""
    return perfil.is_dir() and e_raiz_do_chromium(_nomes(perfil))


def pastas_de_cache(perfil: Path) -> list[Path]:
    """As pastas de cache da raiz e de cada perfil interno (`Default`, `Profile N`).

    Só olha os filhos diretos desses lugares: `Service Worker/CacheStorage`,
    por exemplo, nunca é alcançado.
    """
    lugares = [perfil] + [
        filho
        for filho in sorted(perfil.iterdir())
        if filho.is_dir() and not _e_link(filho) and e_pasta_de_perfil(_nomes(filho))
    ]
    return [
        filho
        for lugar in lugares
        for filho in sorted(lugar.iterdir())
        if filho.is_dir() and not _e_link(filho) and e_pasta_de_cache(filho.name)
    ]


def _tamanho(caminho: Path) -> int:
    if _e_link(caminho):
        return 0
    if caminho.is_file():
        try:
            return caminho.stat().st_size
        except OSError:
            return 0
    total = 0
    for raiz, pastas, arquivos in os.walk(caminho):
        pastas[:] = [p for p in pastas if not _e_link(Path(raiz, p))]
        for nome in arquivos:
            try:
                total += os.lstat(os.path.join(raiz, nome)).st_size
            except OSError:
                continue
    return total


def medir(perfil: Path, *, completa: bool = True) -> Medida:
    """O tamanho do cache e, na completa, o do perfil e as pastas que mais pesam.

    As maiores descem um nível em `Default/`, que é onde mora o grosso
    (`Default/IndexedDB`, `Default/Cache`) e onde mora a pergunta "o que pesa".
    """
    cache = sum(_tamanho(pasta) for pasta in pastas_de_cache(perfil))
    if not completa:
        return Medida(cache=cache)
    itens: list[tuple[str, int]] = []
    for filho in sorted(perfil.iterdir()):
        if filho.is_dir() and not _e_link(filho) and e_pasta_de_perfil(_nomes(filho)):
            itens += [(f"{filho.name}/{neto.name}", _tamanho(neto)) for neto in filho.iterdir()]
        else:
            itens.append((filho.name, _tamanho(filho)))
    maiores = tuple(sorted(itens, key=lambda item: item[1], reverse=True)[:_MAIORES_NO_RELATORIO])
    return Medida(cache=cache, total=sum(t for _, t in itens), maiores=maiores)


def subpastas_por_tamanho(pasta: Path) -> list[tuple[str, int]]:
    """O que pesa dentro de uma pasta, do maior para o menor. Só lê.

    Serve à investigação (`Default/IndexedDB` tem uma pasta por site).
    """
    if not pasta.is_dir():
        return []
    itens = [(filho.name, _tamanho(filho)) for filho in pasta.iterdir()]
    return sorted(itens, key=lambda item: item[1], reverse=True)


def _processo_com_o_perfil(perfil: Path) -> bool:
    """Algum processo vivo foi aberto com este `--user-data-dir`? Sem saber, sim."""
    try:
        import psutil
    except ImportError:  # pragma: no cover — psutil está no requirements.txt
        return True
    try:
        for processo in psutil.process_iter(["cmdline"]):
            linha = processo.info.get("cmdline") or []
            if mesma_pasta(perfil_na_linha_de_comando(linha), str(perfil)):
                return True
    except Exception as exc:  # noqa: BLE001 — não saber vale como aberto
        logger.info("[Cache] nao consegui listar os processos: %s", exc)
        return True
    return False


def _trava_do_navegador_presa(perfil: Path) -> bool:
    if os.path.lexists(perfil / _TRAVA_DO_LINUX):
        return True
    trava = perfil / _TRAVA_DO_WINDOWS
    if not trava.exists():
        return False
    try:
        descritor = os.open(trava, os.O_RDWR)
    except PermissionError:
        return True
    except OSError:
        return False
    os.close(descritor)
    return False


def perfil_aberto(perfil: Path) -> bool:
    """O navegador deste perfil está aberto (ou não dá para afirmar que não)?"""
    return _trava_do_navegador_presa(perfil) or _processo_com_o_perfil(perfil)


def _apagar(caminho: Path, falhas: list[str]) -> None:
    """Apaga arquivo ou pasta inteira, de baixo para cima, anotando o que ficou.

    À mão, e não com `shutil.rmtree`: o `onexc` que conta as falhas sem
    interromper só existe a partir do Python 3.12, e o CI roda o 3.11.
    """
    if caminho.is_dir() and not _e_link(caminho):
        for raiz, pastas, arquivos in os.walk(caminho, topdown=False):
            for nome in arquivos + [p for p in pastas if _e_link(Path(raiz, p))]:
                _remover(Path(raiz, nome), Path.unlink, falhas)
            _remover(Path(raiz), Path.rmdir, falhas, so_se_vazia=True)
    else:
        _remover(caminho, Path.unlink, falhas)


def _remover(caminho: Path, remover, falhas: list[str], *, so_se_vazia: bool = False) -> None:
    if so_se_vazia and any(caminho.iterdir()):
        return  # sobrou algo em uso aí dentro; a falha já foi anotada
    try:
        remover(caminho)
    except OSError:
        falhas.append(str(caminho))


def _esvaziar(pasta: Path) -> list[str]:
    """Apaga o CONTEÚDO da pasta e devolve o que não saiu; a pasta fica."""
    falhas: list[str] = []
    for filho in list(pasta.iterdir()):
        _apagar(filho, falhas)
    return falhas


def _limpar_sem_trava(perfil: Path, *, completa: bool, simular: bool = False) -> Resultado:
    if not estrutura_reconhecida(perfil):
        return Resultado(perfil, "desconhecido")
    if simular:
        return Resultado(perfil, "medido", medir(perfil))
    if perfil_aberto(perfil):
        return Resultado(perfil, "aberto")
    antes = medir(perfil, completa=completa)
    falhas = [falha for pasta in pastas_de_cache(perfil) for falha in _esvaziar(pasta)]
    return Resultado(perfil, "limpo", antes, medir(perfil, completa=completa), falhas)


def limpar(perfil: Path, *, completa: bool = True, simular: bool = False) -> Resultado:
    """Esvazia o cache do perfil, se ele for do Chrome/Edge e estiver fechado.

    `simular` só mede: é o relatório de antes, para conferir sem apagar nada.
    """
    with _trava(perfil):
        resultado = _limpar_sem_trava(perfil, completa=completa, simular=simular)
    _registrar(resultado)
    return resultado


def limpar_quando_fechar(perfil: Path, *, segundos: float = _ESPERA_PELO_FECHAMENTO) -> Resultado:
    """Espera o navegador do perfil sair e então limpa; se ele não sair, não limpa.

    É a faxina do fim do lote: fechada a última aba, o Chrome leva um instante
    para soltar o `lockfile`.
    """
    if not estrutura_reconhecida(perfil):
        return Resultado(perfil, "desconhecido")
    limite = time.monotonic() + segundos
    while perfil_aberto(perfil) and time.monotonic() < limite:
        time.sleep(0.5)
    return limpar(perfil, completa=False)


@contextmanager
def limpo_para_abrir(perfil: Path) -> Iterator[None]:
    """Limpa o cache e segura o perfil até o navegador nascer dentro do bloco.

    A trava é a mesma de `limpar`: uma faxina de fim de lote ou do boot não
    começa a apagar enquanto o robô lança o navegador deste perfil. A faxina
    nunca impede a abertura.
    """
    with _trava(perfil):
        try:
            _registrar(_limpar_sem_trava(perfil, completa=False))
        except Exception as exc:  # noqa: BLE001 — cache sujo não impede publicar
            logger.warning("[Cache] faxina do perfil %s falhou: %s", perfil.name, exc)
        yield


def perfis_da_instancia(instancia: Path | None = None) -> list[Path]:
    """Todas as pastas `channels/<canal>/browser/<perfil>/` da instância."""
    raiz = instancia or channel_paths.instance_root()
    return sorted(p for p in raiz.glob("channels/*/browser/*") if p.is_dir() and not _e_link(p))


def limpar_perfis_fechados(
    instancia: Path | None = None, *, simular: bool = False
) -> list[Resultado]:
    """A faxina do boot: cada perfil, um por vez; os abertos ficam para depois."""
    resultados: list[Resultado] = []
    for perfil in perfis_da_instancia(instancia):
        try:
            resultados.append(limpar(perfil, simular=simular))
        except Exception as exc:  # noqa: BLE001 — um perfil não derruba a faxina dos outros
            logger.warning("[Cache] faxina do perfil %s falhou: %s", perfil, exc)
    if resultados:
        logger.info("[Cache] perfis do navegador do robo:\n%s", relatorio(resultados))
    return resultados


def _registrar(resultado: Resultado) -> None:
    if resultado.situacao == "limpo" and resultado.antes and resultado.depois:
        logger.info(
            "[Cache] %s: cache %s -> %s%s",
            resultado.perfil.name,
            tamanho_legivel(resultado.antes.cache),
            tamanho_legivel(resultado.depois.cache),
            f"; {len(resultado.nao_apagados)} item(ns) em uso" if resultado.nao_apagados else "",
        )
    elif resultado.situacao == "aberto":
        logger.info("[Cache] %s: navegador aberto, cache mantido", resultado.perfil.name)


def relatorio(resultados: list[Resultado]) -> str:
    """O relatório de tamanho por perfil, antes e depois, em texto."""
    linhas = [f"{'perfil':<30} {'situacao':<13} {'antes':>10} {'depois':>10} {'cache antes':>12}"]
    for r in resultados:
        nome = f"{r.perfil.parent.parent.name}/{r.perfil.name}"
        antes = _total(r.antes)
        depois = _total(r.depois)
        cache = tamanho_legivel(r.antes.cache) if r.antes else "-"
        linhas.append(f"{nome:<30} {r.situacao:<13} {antes:>10} {depois:>10} {cache:>12}")
        medida = r.depois or r.antes
        for item, tamanho in medida.maiores if medida else ():
            linhas.append(f"{'':<4}{item:<40} {tamanho_legivel(tamanho):>10}")
    return "\n".join(linhas)


def _total(medida: Medida | None) -> str:
    return tamanho_legivel(medida.total) if medida and medida.total is not None else "-"
