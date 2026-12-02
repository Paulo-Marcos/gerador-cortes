"""Os testes que leem o repositório como DADO, achados pelo que escrevem (D-1269).

O portão enxuto escolhe os testes por quem importa o arquivo tocado. Um teste que varre
pastas ou abre arquivo do projeto não importa ninguém: a `opacidadeArbitraria` barrou a
D-1244 no portão completo, e nem o `vitest related` nem o grafo do Python a escolhem.
Esses testes rodam SEMPRE, dos dois lados. Os marcados `integration` são a exceção: o
portão os deixa para o CI e a release (`-m "not integration"`), nos dois modos.

Nada de lista à mão, que envelhece no primeiro teste novo: a marca é o meio de ler.

- Frontend: só se chega ao disco (ou ao git) por um módulo do Node, por
  `import.meta.glob` ou por um import `?raw`. Vale também o apoio que os testes
  importam (`catraca.ts`): o `vitest related` acha quem o usa.
- Backend: os `test_*.py` da raiz de `backend/tests` já rodam sempre; nas subpastas,
  quem se localiza no disco (`__file__`, a raiz do repositório, a pasta corrente) ou lê
  o fonte de um módulo (`getsource`).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

LE_NO_FRONTEND = re.compile(
    r"""['"]node:|['"](?:fs|fs/promises|child_process|module)['"]|import\.meta\.glob|\?raw\b"""
)
LE_NO_BACKEND = re.compile(
    r"__file__|_REPO_ROOT|\b_?RAIZ\b|_BACKEND_ROOT|\bgetsource|\bcwd\b|\bls-files\b"
)


def _que_casam(raiz: Path, arquivos: Iterable[Path], marca: re.Pattern[str]) -> list[str]:
    """Os que têm a marca, relativos à raiz."""
    return sorted(
        a.relative_to(raiz).as_posix()
        for a in arquivos
        if marca.search(a.read_text(encoding="utf-8", errors="replace"))
    )


def leitores_do_frontend(raiz: Path) -> list[str]:
    fontes = (raiz / "frontend" / "src").rglob("*.ts*")
    return _que_casam(raiz, (f for f in fontes if f.suffix in (".ts", ".tsx")), LE_NO_FRONTEND)


def leitores_do_backend(raiz: Path) -> list[str]:
    """Testes e módulos de apoio; quem importa o apoio sai do grafo de imports."""
    return _que_casam(raiz, (raiz / "backend" / "tests").rglob("*.py"), LE_NO_BACKEND)
