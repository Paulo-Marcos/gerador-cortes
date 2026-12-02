"""Portão enxuto: "a base é o próprio HEAD" se decide pelo tree, não pelo commit (D-1267).

A auditoria do D-1264 (achado N2) mostrou que a passagem com base igual ao HEAD só
deixava de ser anotada quando os SHAs dos commits coincidiam. Um commit vazio sobre
a base tem outro SHA e o mesmo tree: a passagem no delta anotava esse tree como
enxuto, e o tree era o da base que passou no completo. A base perdia a validade e o
próximo ship rodava completo sem precisar. Repositório de mentira vem de
`test_portao_delta_d1264.py`.
"""

from tests.test_portao_delta_d1264 import _mudar, delta, repo  # noqa: F401 — fixture


def test_commit_vazio_sobre_a_base_nao_rebaixa_a_passagem_completa(repo):  # noqa: F811
    base = _mudar(repo, "backend/app/a.py")
    repo.passou(base)
    repo.git("commit", "--quiet", "--allow-empty", "-m", "vazio")

    decisao = repo.decidir()
    delta.registrar_passagem(decisao)

    assert decisao.modo == "delta"
    assert decisao.head != base
    assert not (repo.guia / delta.REGISTRO_DE_MODOS).exists()
    assert repo.decidir().base == base
    assert decisao.arvore_da_base == decisao.arvore


def test_tree_diferente_da_base_segue_anotado_como_enxuto(repo):  # noqa: F811
    base = _mudar(repo, "backend/app/a.py")
    repo.passou(base)
    _mudar(repo, "backend/app/b.py")

    decisao = repo.decidir()
    delta.registrar_passagem(decisao)

    assert decisao.modo == "delta"
    assert delta._trees_enxutos(repo.guia) == {decisao.arvore}
