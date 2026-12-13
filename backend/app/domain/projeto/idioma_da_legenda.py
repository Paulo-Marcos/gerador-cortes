"""Qual legenda pedir ao YouTube e qual baixada vira a transcrição (D-940, D-1286).

RN-48: pede-se só a faixa ORIGINAL da legenda automática (`<idioma>-orig`),
nunca uma tradução. O YouTube às vezes rotula a fala errado: a live pVpYFXQS5Gk,
em português, era `pt-orig` quando foi baixada (02/12/2026) e virou `en-orig`
depois. Pedir `pt` nesse caso devolve a tradução automática de uma fala tratada
como inglês ("Língua estrangeira", "[música]"), e as traduções tomam HTTP 429
(yt-dlp, issue #13831). A original, mesmo rotulada errado, é a fala que existe;
se ela vier sem fala (RN-47), o que vem no lugar é a RN-49.

Medido nos `info.json` da PROD em 13/12/2026: 227 das 230 lives têm exatamente uma
faixa `-orig` e nenhuma tem legenda enviada à mão — por isso só a automática.
"""

from pathlib import Path

# Regex do `--sub-lang` do yt-dlp, que casa com `fullmatch`: só as originais.
FAIXA_ORIGINAL = r".*-orig"

# D-940: depois da original, a ordem de antes. Ela ainda decide entre arquivos
# baixados por versões anteriores do app, que ficam na pasta `subtitles/`: o
# yt-dlp sobrescreve o idioma que pede, não os outros.
PRIORIDADE_DE_IDIOMA = ("pt", "pt-BR", "pt-PT", "en")
_PORTUGUES_ORIGINAL = "pt-orig"
_SUFIXO_ORIGINAL = "-orig"


def _idioma(arquivo: Path) -> str:
    """`sub.pt-BR.json3` → `pt-BR`."""
    return Path(arquivo.stem).suffix.lstrip(".")


def ordenar_por_idioma(arquivos: list[Path]) -> list[Path]:
    """A original primeiro (a portuguesa antes), depois a ordem antiga, o resto por último."""

    def _posicao(arquivo: Path) -> int:
        idioma = _idioma(arquivo)
        if idioma == _PORTUGUES_ORIGINAL:
            return 0
        if idioma.endswith(_SUFIXO_ORIGINAL):
            return 1
        if idioma in PRIORIDADE_DE_IDIOMA:
            return 2 + PRIORIDADE_DE_IDIOMA.index(idioma)
        return 2 + len(PRIORIDADE_DE_IDIOMA)

    return sorted(arquivos, key=_posicao)
