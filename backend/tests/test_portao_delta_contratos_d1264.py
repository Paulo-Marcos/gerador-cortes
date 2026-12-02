"""Portão enxuto: o delta não dá verde onde o completo daria vermelho (D-1264, auditoria).

A auditoria do PR #512 achou caminhos em que o delta escaparia do que o completo
pega: testes de acordo que leem o arquivo do outro lado sem importá-lo, arquivos
fora do que o delta sabe seguir, falha do git virando "0 arquivos", base informada
que não é deste PR, e a anotação do modo que se perdia ou mentia. Repositório de
mentira e dublê do Popen vêm de `test_portao_delta_d1264.py`.
"""

import json

import pytest

from tests.test_portao_delta_d1264 import (  # noqa: F401 — fixtures e apoio do teste irmão
    _m,
    _mudar,
    _rodar,
    delta,
    portao,
    raiz_com_venv,
    repo,
)

# --- só entra no delta o que ele sabe seguir ----------------------------------------


@pytest.mark.parametrize(
    "caminho",
    [
        "video-renderer/protocol/job.schema.json",
        "video-renderer/native_worker.js",
        "video-renderer/theme.config.json",
        "scripts/capturar.ps1",
        "examples/canal.yaml",
        "dev.ps1",
    ],
)
def test_fora_das_pastas_que_o_delta_segue_roda_completo(caminho):
    veredito = delta.classificar_delta([_m(caminho)])

    assert not veredito.pequeno
    assert caminho in veredito.motivo


@pytest.mark.parametrize(
    "caminho",
    ["video-renderer/src/Cena.tsx", "docs/adr/0001.md", "AGENTS.md", "changelog.d/D-1.md"],
)
def test_src_do_renderer_docs_e_md_da_raiz_cabem_no_delta(caminho):
    assert delta.classificar_delta([_m(caminho)]).pequeno


# --- testes de acordo: citam o arquivo do outro lado pelo nome --------------------


def _arvore_de_acordo(raiz) -> None:
    arquivos = {
        "backend/app/__init__.py": "",
        "backend/app/domain/__init__.py": "",
        "backend/app/domain/motivo_apagado.py": "MOTIVOS = ('a',)\n",
        "backend/tests/__init__.py": "",
        "backend/tests/domain/__init__.py": "",
        "backend/tests/domain/test_instrucao.py": (
            "ALVO = RAIZ / 'frontend' / 'src' / 'lib' / 'manualPrompt.ts'\n"
        ),
        "backend/tests/domain/test_alheio.py": "def test_x(): pass\n",
        "frontend/src/lib/manualPrompt.ts": "export const p = 1\n",
        "frontend/src/features/editor/__tests__/motivoApagado.test.ts": (
            "const DOMINIO = resolve(__dirname, '../../backend/app/domain/motivo_apagado.py');\n"
        ),
        "frontend/src/features/editor/__tests__/alheio.test.ts": "test('x', () => {})\n",
    }
    for caminho, texto in arquivos.items():
        (raiz / caminho).parent.mkdir(parents=True, exist_ok=True)
        (raiz / caminho).write_text(texto, encoding="utf-8")


def test_acha_quem_cita_o_tocado_dos_dois_lados(tmp_path):
    _arvore_de_acordo(tmp_path)

    backend, frontend = delta.citantes(
        tmp_path, ["backend/app/domain/motivo_apagado.py", "frontend/src/lib/manualPrompt.ts"]
    )

    assert backend == ["backend/tests/domain/test_instrucao.py"]
    assert frontend == ["frontend/src/features/editor/__tests__/motivoApagado.test.ts"]


def test_python_tocado_leva_o_teste_de_acordo_do_frontend(raiz_com_venv, monkeypatch, capsys):  # noqa: F811
    """Trocar um rótulo em motivo_apagado.py reprova o motivoApagado.test.ts (medido)."""
    _arvore_de_acordo(raiz_com_venv.pasta)
    raiz_com_venv.passou(raiz_com_venv.commit("acordo"))
    _mudar(raiz_com_venv, "backend/app/domain/motivo_apagado.py", "MOTIVOS = ('b',)\n")

    codigo, comandos, _ = _rodar(raiz_com_venv, monkeypatch, capsys)

    assert codigo == 0
    vitest = comandos[-1][1]
    assert vitest[:4] == ["npx", "vitest", "related", "--run"]
    assert "src/features/editor/__tests__/motivoApagado.test.ts" in vitest
    assert delta.CATRACA_DE_FUNCAO_DO_FRONT in vitest
    assert "src/features/editor/__tests__/alheio.test.ts" not in vitest


def test_frontend_tocado_leva_o_teste_de_acordo_do_backend(raiz_com_venv, monkeypatch, capsys):  # noqa: F811
    _arvore_de_acordo(raiz_com_venv.pasta)
    raiz_com_venv.passou(raiz_com_venv.commit("acordo"))
    _mudar(raiz_com_venv, "frontend/src/lib/manualPrompt.ts", "export const p = 2\n")

    codigo, comandos, _ = _rodar(raiz_com_venv, monkeypatch, capsys)

    assert codigo == 0
    comando_do_backend = next(c[1] for c in comandos if c[1][:3] == ["python", "-m", "pytest"])
    assert "tests/domain/test_instrucao.py" in comando_do_backend
    assert "tests/domain/test_alheio.py" not in comando_do_backend


# --- a base -----------------------------------------------------------------------


def test_falha_do_git_diff_roda_completo(repo, monkeypatch):  # noqa: F811
    head = _mudar(repo, "backend/app/a.py")
    repo.passou(head)
    _mudar(repo, "backend/app/b.py")
    git_de_verdade = delta._git

    def diff_quebrado(raiz, ambiente, *argumentos):
        return None if "diff" in argumentos else git_de_verdade(raiz, ambiente, *argumentos)

    monkeypatch.setattr(delta, "_git", diff_quebrado)

    decisao = repo.decidir()

    assert decisao.modo == "completo"
    assert "diff" in decisao.motivo


def test_guia_gate_base_no_ponto_da_main_e_aceita(repo):  # noqa: F811
    """De fora do PR, mas provado pelo CI: é a base do primeiro ship (D-1269)."""
    _mudar(repo, "backend/app/a.py")

    decisao = repo.decidir(GUIA_GATE_BASE=repo.main)

    assert (decisao.modo, decisao.base) == ("delta", repo.main)
    assert "GUIA_GATE_BASE" in decisao.origem_da_base


def test_guia_gate_base_que_passou_so_no_delta_roda_completo(repo):  # noqa: F811
    completo = _mudar(repo, "backend/app/a.py")
    repo.passou(completo)
    _mudar(repo, "backend/app/b.py")
    enxuta = repo.decidir()
    delta.registrar_passagem(enxuta)
    _mudar(repo, "backend/app/c.py")

    decisao = repo.decidir(GUIA_GATE_BASE=enxuta.head)

    assert decisao.modo == "completo"
    assert "GUIA_GATE_BASE" in decisao.motivo


# --- a anotação do modo -----------------------------------------------------------


def _anotacoes(repo) -> list[dict]:  # noqa: F811
    arquivo = repo.guia / delta.REGISTRO_DE_MODOS
    return [json.loads(linha) for linha in arquivo.read_text(encoding="utf-8").splitlines()]


def test_base_igual_ao_head_nao_rebaixa_a_passagem_completa(repo):  # noqa: F811
    head = _mudar(repo, "backend/app/a.py")
    repo.passou(head)

    decisao = repo.decidir()
    delta.registrar_passagem(decisao)

    assert decisao.base == head
    assert not (repo.guia / delta.REGISTRO_DE_MODOS).exists()
    assert repo.decidir().base == head


def test_anotacao_so_acrescenta_e_vale_a_ultima_de_cada_tree(repo):  # noqa: F811
    completo = _mudar(repo, "backend/app/a.py")
    repo.passou(completo)
    _mudar(repo, "backend/app/b.py")
    delta.registrar_passagem(repo.decidir())
    delta.registrar_passagem(repo.decidir(GUIA_GATE_MODE="full"))

    anotacoes = _anotacoes(repo)

    assert [a["modo"] for a in anotacoes] == ["delta", "completo"]
    assert anotacoes[0]["tree"] == anotacoes[1]["tree"]
    assert delta._trees_enxutos(repo.guia) == set()


def test_linha_cortada_na_anotacao_nao_derruba_a_leitura(repo):  # noqa: F811
    (repo.guia / delta.REGISTRO_DE_MODOS).write_text(
        '{"tree": "abc", "modo": "delta"}\n{"tree": "de', encoding="utf-8"
    )

    assert delta._trees_enxutos(repo.guia) == {"abc"}


def test_delta_verde_sem_anotacao_reprova(raiz_com_venv, monkeypatch, capsys):  # noqa: F811
    _mudar(raiz_com_venv, "backend/app/domain/regra.py", "LIMITE = 2\n")

    def disco_cheio(decisao):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(delta, "registrar_passagem", disco_cheio)

    codigo, _, saida = _rodar(raiz_com_venv, monkeypatch, capsys)

    assert codigo == 1
    assert "anotação do modo falhou" in saida
