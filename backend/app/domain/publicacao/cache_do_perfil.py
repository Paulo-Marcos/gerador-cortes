"""O que é cache regenerável no perfil do navegador do robô, e o que é sessão (D-1299).

## Por que o perfil crescia sem parar

O Chrome (e o Edge) do robô nasce com `--user-data-dir` apontando para
`instance/channels/<canal>/browser/<perfil>/`: a pasta INTEIRA é o perfil,
no layout padrão do Chromium — `Local State` na raiz, e o perfil em si em
`Default/` (ou `Profile N/`), com o `Preferences` dentro. Ninguém poda esse
cache: medido em 16/12/2026, 4,1 GB dos 10,6 GB de `browser/` na PROD eram
cache, e o DEV chegou a 6,8 GB.

## A fronteira entre o que sai e o que fica

Sai só o que o navegador refaz sozinho na próxima visita: o cache HTTP
(`Cache`), o JavaScript compilado (`Code Cache`) e os caches da GPU
(`GPUCache`, `GrShaderCache`, `ShaderCache`, `Dawn*Cache`). Apagá-los custa,
no pior caso, uma primeira página mais lenta.

Fica tudo o que guarda o login: `Cookies`, `Local Storage`, `IndexedDB`,
`Session Storage`, `Login Data`, `Preferences`. Não há lista de "o que fica"
aqui de propósito: o critério é a lista fechada do que SAI, por nome exato.
Pasta que não está nela não é tocada, por mais que pareça cache
(`Service Worker/CacheStorage`, `GraphiteDawnCache`): na dúvida, fica.
"""

from __future__ import annotations

from collections.abc import Iterable
from fnmatch import fnmatchcase

# Nomes exatos, com a caixa que o Chromium usa. `Cache` cobre `Cache/Cache_Data`.
PASTAS_DE_CACHE: frozenset[str] = frozenset(
    {"Cache", "Code Cache", "GPUCache", "GrShaderCache", "ShaderCache"}
)
# DawnCache, DawnGraphiteCache, DawnWebGPUCache: o nome muda entre versões.
PADRAO_DO_DAWN = "Dawn*Cache"

# O que marca a raiz de um `--user-data-dir` e o que marca um perfil dentro dele.
ARQUIVO_DA_RAIZ = "Local State"
ARQUIVO_DO_PERFIL = "Preferences"

# Teto do cache HTTP, por perfil. O robô abre sempre as mesmas poucas páginas
# (Studio do TikTok, Instagram, Studio do YouTube, ChatGPT); 256 MB guardam o
# que elas repetem, e a limpeza a cada abertura zera o resto.
LIMITE_DO_CACHE_EM_MB = 256


def e_pasta_de_cache(nome: str) -> bool:
    """A pasta com este nome é cache regenerável?

    >>> [e_pasta_de_cache(n) for n in ("Cache", "Code Cache", "DawnWebGPUCache")]
    [True, True, True]
    >>> [e_pasta_de_cache(n) for n in ("IndexedDB", "Local Storage", "cache", "GraphiteDawnCache")]
    [False, False, False, False]
    """
    return nome in PASTAS_DE_CACHE or fnmatchcase(nome, PADRAO_DO_DAWN)


def e_raiz_do_chromium(nomes: Iterable[str]) -> bool:
    """Os nomes desta pasta são os da raiz de um perfil do Chrome/Edge?

    É a confirmação da estrutura antes de apagar: uma pasta de perfil que não
    tem o `Local State` não foi criada pelo navegador, e nada nela é tocado.

    >>> e_raiz_do_chromium(["Local State", "Default", "GrShaderCache"])
    True
    >>> e_raiz_do_chromium(["Default", "Cache"])
    False
    """
    return ARQUIVO_DA_RAIZ in set(nomes)


def e_pasta_de_perfil(nomes: Iterable[str]) -> bool:
    """Os nomes desta pasta são os de um perfil (`Default`, `Profile 1`)?

    >>> e_pasta_de_perfil(["Preferences", "Cookies", "Cache"])
    True
    >>> e_pasta_de_perfil(["Cache_Data"])
    False
    """
    return ARQUIVO_DO_PERFIL in set(nomes)


def argumento_do_limite() -> str:
    """O argumento que limita o cache HTTP no lançamento do navegador.

    Vale para o `Cache`; o `Code Cache` e os da GPU têm teto próprio do
    Chromium, e o que passar dele sai na limpeza da abertura seguinte.

    >>> argumento_do_limite()
    '--disk-cache-size=268435456'
    """
    return f"--disk-cache-size={LIMITE_DO_CACHE_EM_MB * 1024 * 1024}"


def tamanho_legivel(bytes_: int) -> str:
    """Bytes no formato do relatório.

    >>> [tamanho_legivel(n) for n in (0, 1536, 5 * 1024**2, 3 * 1024**3 // 2)]
    ['0 B', '1.5 KB', '5.0 MB', '1.50 GB']
    """
    for unidade, casas, base in (("GB", 2, 1024**3), ("MB", 1, 1024**2), ("KB", 1, 1024)):
        if bytes_ >= base:
            return f"{bytes_ / base:.{casas}f} {unidade}"
    return f"{bytes_} B"
