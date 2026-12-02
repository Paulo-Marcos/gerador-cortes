"""O portão enxuto já no primeiro ship: a base é o ponto da main (D-1269).

O primeiro ship de todo PR rodava o portão completo (7 a 21 min, um por vez), e o CI
repetia tudo e mais em ~8 min. A base passa a ser o último completo deste PR ou, sem
ele, o ponto da main de onde o PR saiu. O que não pode mudar: deltas não se encadeiam,
o sensível segue completo, `GUIA_GATE_MODE=full` manda, e o portão não usa a rede.
Repositório de mentira e dublê do Popen vêm de `test_portao_delta_d1264.py`.
"""

import pytest

from tests.test_portao_delta_d1264 import (  # noqa: F401 — fixtures e apoio do teste irmão
    Repo,
    _m,
    _mudar,
    delta,
    repo,
)


def _caminhos(decisao) -> list[str]:
    return [m.caminho for m in decisao.mudancas]


# --- a base do primeiro ship -------------------------------------------------------


def test_primeiro_ship_pequeno_roda_no_delta_desde_o_ponto_da_main(repo):  # noqa: F811
    _mudar(repo, "backend/app/a.py")
    _mudar(repo, "docs/qualidade.md", "# q\n")

    decisao = repo.decidir()

    assert decisao.modo == "delta", decisao.motivo
    assert decisao.base == repo.main
    assert _caminhos(decisao) == ["backend/app/a.py", "docs/qualidade.md"], "o PR inteiro"
    assert "ponto da main" in delta.anunciar(decisao)


def test_main_que_andou_depois_nao_entra_no_delta(repo):  # noqa: F811
    """A base é de onde o PR saiu, não a ponta: o que a main ganhou não é deste PR."""
    _mudar(repo, "backend/app/a.py")
    repo.git("switch", "--quiet", "main")
    repo.git("update-ref", "refs/remotes/origin/main", _mudar(repo, "backend/requirements.txt"))
    repo.git("switch", "--quiet", "d-999-pr")

    decisao = repo.decidir()

    assert decisao.modo == "delta", decisao.motivo
    assert decisao.base == repo.main
    assert _caminhos(decisao) == ["backend/app/a.py"]


def test_rebase_sobre_a_main_nova_anda_a_base(repo):  # noqa: F811
    _mudar(repo, "backend/app/a.py")
    repo.git("switch", "--quiet", "main")
    nova = _mudar(repo, "backend/requirements.txt")
    repo.git("update-ref", "refs/remotes/origin/main", nova)
    repo.git("switch", "--quiet", "d-999-pr")
    repo.git("rebase", "--quiet", "main")

    decisao = repo.decidir()

    assert decisao.base == nova
    assert _caminhos(decisao) == ["backend/app/a.py"]


def test_completo_neste_pr_segue_sendo_a_base_mais_perto(repo):  # noqa: F811
    head = _mudar(repo, "backend/app/a.py")
    repo.passou(head)
    _mudar(repo, "backend/app/b.py")

    decisao = repo.decidir()

    assert decisao.base == head
    assert "gate-passed.json" in decisao.origem_da_base


@pytest.mark.parametrize(
    "caminho",
    ["backend/requirements.txt", "bin/portao.py", "backend/openapi.json", "frontend/src/a.css"],
)
def test_primeiro_ship_que_toca_sensivel_roda_completo(repo, caminho):  # noqa: F811
    _mudar(repo, "backend/app/a.py")
    _mudar(repo, caminho, "x\n")

    decisao = repo.decidir()

    assert decisao.modo == "completo"
    assert caminho in decisao.motivo


def test_sensivel_num_commit_antigo_do_pr_nao_escapa(repo):  # noqa: F811
    """O delta é o PR inteiro: um commit novo e pequeno não esconde o velho."""
    _mudar(repo, "backend/pyproject.toml", "[tool]\n")
    _mudar(repo, "backend/app/a.py")

    assert repo.decidir().modo == "completo"


def test_head_na_propria_main_roda_completo(repo):  # noqa: F811
    """Sem commit à frente da main, um delta de 0 arquivos seria um verde vazio."""
    decisao = repo.decidir()

    assert decisao.modo == "completo"
    assert "main" in decisao.motivo


def test_sem_a_main_remota_roda_completo(repo):  # noqa: F811
    _mudar(repo, "backend/app/a.py")
    repo.git("update-ref", "-d", "refs/remotes/origin/main")

    assert repo.decidir().modo == "completo"


# --- o contrato com o Guia ----------------------------------------------------------


def test_full_do_guia_013_no_primeiro_ship_roda_completo(repo):  # noqa: F811
    _mudar(repo, "backend/app/a.py")

    decisao = repo.decidir(GUIA_GATE_MODE="full", GUIA_GATE_BASE="")

    assert decisao.modo == "completo"
    assert "GUIA_GATE_MODE=full" in decisao.motivo


def test_delta_do_guia_sem_base_usa_o_ponto_da_main(repo):  # noqa: F811
    _mudar(repo, "backend/app/a.py")

    decisao = repo.decidir(GUIA_GATE_MODE="delta", GUIA_GATE_BASE="")

    assert (decisao.modo, decisao.base) == ("delta", repo.main)


def test_guia_gate_base_no_ponto_da_main_vale(repo):  # noqa: F811
    _mudar(repo, "backend/app/a.py")

    decisao = repo.decidir(GUIA_GATE_BASE=repo.main)

    assert (decisao.modo, decisao.base) == ("delta", repo.main)


def test_guia_gate_base_em_outro_commit_da_main_roda_completo(repo):  # noqa: F811
    antiga = repo.main
    repo.git("switch", "--quiet", "main")
    repo.git("update-ref", "refs/remotes/origin/main", _mudar(repo, "backend/app/m.py"))
    repo.git("switch", "--quiet", "-c", "d-998-pr")
    _mudar(repo, "backend/app/a.py")

    decisao = repo.decidir(GUIA_GATE_BASE=antiga)

    assert decisao.modo == "completo"
    assert "GUIA_GATE_BASE" in decisao.motivo


# --- git que falha nunca abre o portão ------------------------------------------------


def _quebrar(monkeypatch, *argumentos: str) -> None:
    """Só esta chamada do git falha (ou estoura o prazo), como com a CPU cheia."""
    de_verdade = delta._git

    def git(raiz, ambiente, *pedidos):
        return None if pedidos == argumentos else de_verdade(raiz, ambiente, *pedidos)

    monkeypatch.setattr(delta, "_git", git)


def test_sem_saber_o_head_a_main_nao_serve_de_base(repo, monkeypatch):  # noqa: F811
    """`base != None` era verdade: HEAD na própria main virava um delta de 0 arquivos."""
    _quebrar(monkeypatch, "rev-parse", "HEAD")

    assert repo.decidir().modo == "completo"


@pytest.mark.parametrize(
    "argumentos",
    [
        ("rev-parse", "HEAD^{tree}"),
        ("rev-parse", "--path-format=absolute", "--git-common-dir"),
    ],
)
def test_delta_que_nao_poderia_ser_anotado_roda_completo(repo, monkeypatch, argumentos):  # noqa: F811
    """Sem o tree ou a pasta do Guia a anotação é pulada, e o enxuto viraria base."""
    _mudar(repo, "backend/app/a.py")
    _quebrar(monkeypatch, *argumentos)

    assert repo.decidir().modo == "completo"


def test_base_explicita_de_tree_desconhecido_roda_completo(repo, monkeypatch):  # noqa: F811
    """Sem o tree não dá para saber se ela passou só no delta."""
    base = _mudar(repo, "backend/app/a.py")
    _mudar(repo, "backend/app/b.py")
    _quebrar(monkeypatch, "rev-parse", f"{base}^{{tree}}")

    assert repo.decidir(GUIA_GATE_BASE=base).modo == "completo"


@pytest.mark.parametrize("comando", ["merge-base", "rev-list"])
def test_git_que_falha_ao_achar_a_base_nunca_encurta_o_delta(repo, monkeypatch, comando):  # noqa: F811
    _mudar(repo, "backend/app/a.py")
    _mudar(repo, "backend/app/b.py")
    de_verdade = delta._git
    monkeypatch.setattr(
        delta, "_git", lambda r, a, *p: None if p[0] == comando else de_verdade(r, a, *p)
    )

    decisao = repo.decidir()

    assert decisao.modo == "completo" or len(decisao.mudancas) == 2


# --- deltas não se encadeiam --------------------------------------------------------


def _passar_enxuto(repo: Repo) -> None:  # noqa: F811
    """Um ship enxuto no Guia 0.12: o portão anota o modo e o Guia grava a saída 0."""
    delta.registrar_passagem(repo.decidir())
    repo.passou(repo.git("rev-parse", "HEAD"))


def test_o_ship_enxuto_nao_vira_base_do_seguinte(repo):  # noqa: F811
    _mudar(repo, "backend/app/a.py")
    _passar_enxuto(repo)
    _mudar(repo, "backend/app/b.py")

    decisao = repo.decidir()

    assert decisao.base == repo.main
    assert _caminhos(decisao) == ["backend/app/a.py", "backend/app/b.py"]


def test_base_explicita_no_proprio_head_nao_faz_dele_uma_base(repo):  # noqa: F811
    """Um commit do PR que ninguém provou, dado como base de si mesmo: 0 arquivos, verde.
    Sem a anotação, o ship seguinte partiria dele como se tivesse passado no completo."""
    head = _mudar(repo, "backend/app/a.py")
    delta.registrar_passagem(repo.decidir(GUIA_GATE_BASE=head))
    repo.passou(head)
    _mudar(repo, "backend/app/b.py")

    decisao = repo.decidir()

    assert decisao.base == repo.main
    assert _caminhos(decisao) == ["backend/app/a.py", "backend/app/b.py"]


def test_o_teto_vale_para_o_acumulado_de_varios_ships_enxutos(repo):  # noqa: F811
    metade = "x = 1\n" * (delta.LIMITE_DE_LINHAS // 2)
    _mudar(repo, "backend/app/a.py", metade)
    _passar_enxuto(repo)
    _mudar(repo, "backend/app/b.py", metade)
    assert repo.decidir().modo == "delta"
    _passar_enxuto(repo)
    _mudar(repo, "backend/app/c.py", "y = 1\n")

    decisao = repo.decidir()

    assert decisao.modo == "completo"
    assert "linhas" in decisao.motivo


def test_base_na_main_vale_mesmo_com_o_tree_dela_anotado_como_enxuto(repo):  # noqa: F811
    """O squash de um PR em dia tem o tree do head que passou enxuto; quem o provou por
    inteiro foi o CI, e ele segue sendo o ponto da main do PR seguinte."""
    _mudar(repo, "backend/app/a.py")
    _passar_enxuto(repo)
    repo.git("switch", "--quiet", "main")
    repo.git("merge", "--quiet", "--squash", "d-999-pr")
    squash = repo.commit("a (#1)")
    repo.git("update-ref", "refs/remotes/origin/main", squash)
    repo.git("switch", "--quiet", "-c", "d-998-pr")
    _mudar(repo, "backend/app/b.py")

    decisao = repo.decidir()

    assert (decisao.modo, decisao.base) == ("delta", squash)
    assert _caminhos(decisao) == ["backend/app/b.py"]


# --- sem rede ------------------------------------------------------------------------


def test_a_decisao_so_usa_git_local(repo, monkeypatch):  # noqa: F811
    _mudar(repo, "backend/app/a.py")
    de_verdade, chamados = delta.subprocess.run, []

    def espiar(comando, **kwargs):
        chamados.append(list(comando))
        return de_verdade(comando, **kwargs)

    monkeypatch.setattr(delta.subprocess, "run", espiar)

    assert repo.decidir().modo == "delta"
    assert chamados and {c[0] for c in chamados} == {"git"}
    assert not {"fetch", "pull", "ls-remote", "remote", "push"} & {a for c in chamados for a in c}


# --- o teto --------------------------------------------------------------------------


def test_o_teto_do_pr_inteiro_cabe_num_pr_comum_do_projeto():
    """Medido nos 150 últimos commits da main: 78 dos 98 sem arquivo proibido cabem."""
    assert delta.classificar_delta([_m(f"backend/app/m{i}.py", 40) for i in range(25)]).pequeno
    assert not delta.classificar_delta([_m(f"docs/{i}.md", 1) for i in range(26)]).pequeno
    assert not delta.classificar_delta([_m("docs/a.md", 1001)]).pequeno
