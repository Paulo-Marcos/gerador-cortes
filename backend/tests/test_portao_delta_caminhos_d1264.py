"""Portão enxuto: caminhos que o delta precisa seguir certo (D-1264).

Complementa `test_portao_delta_d1264.py` (de onde vêm o repositório de mentira e o
dublê do Popen): caminho com acento chega ao delta como está, e mudança no
`video-renderer/src` chega ao `vitest related` do frontend, que importa o renderer
pelo alias `@video-renderer`.
"""

from tests.test_portao_delta_d1264 import (  # noqa: F401 — fixtures e apoio do teste irmão
    _mudar,
    _rodar,
    raiz_com_venv,
    repo,
)


def test_caminho_com_acento_chega_sem_aspas(repo):  # noqa: F811
    """Com o core.quotePath ligado, o git devolveria `"docs/decis\\303\\243o.md"`."""
    head = _mudar(repo, "backend/app/a.py")
    repo.passou(head)
    _mudar(repo, "docs/decisão.md", "# decisão\n")

    decisao = repo.decidir()

    assert decisao.modo == "delta", decisao.motivo
    assert [m.caminho for m in decisao.mudancas] == ["docs/decisão.md"]
    assert decisao.mudancas[0].linhas == 1


def test_delta_no_renderer_roda_o_vitest_do_frontend(raiz_com_venv, monkeypatch, capsys):  # noqa: F811
    repo = raiz_com_venv
    _mudar(repo, "video-renderer/src/Cena.tsx", "export const cena = 1\n")

    codigo, comandos, _ = _rodar(repo, monkeypatch, capsys)

    assert codigo == 0
    nomes = [" ".join(c[1][:3]) for c in comandos]
    assert "npm run lint" in nomes and "npx tsc --noEmit" in nomes
    related = next(c[1] for c in comandos if c[1][:3] == ["npx", "vitest", "related"])
    assert "../video-renderer/src/Cena.tsx" in related
