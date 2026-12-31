"""O pacote do Remotion que ficou pela metade não é publicado nem usado.

O `remotion bundle` pode sair com código 0 sem ter escrito o pacote: basta o webpack
nunca responder e o Node ficar sem trabalho. O gerador acreditava no código, publicava
a pasta vazia, e o `still` seguinte tomava o caminho dela por nome de composição:
"Could not find composition with ID ...", um erro que aponta para o lugar errado.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import app.services.palco_short_png as psp
import pytest

pytestmark = [
    pytest.mark.integration,  # sobe o node de verdade (D-751)
    pytest.mark.skipif(shutil.which("node") is None, reason="sem node"),
]

# Faz o papel do `npx remotion`: anota o comando e, no `bundle`, deixa o que o teste pedir.
_NPX_FALSO = """
import { appendFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
const [, comando, ...resto] = process.argv.slice(2);
appendFileSync(process.env.CHAMADAS, `${comando}\\n`);
if (comando === "bundle" && process.env.BUNDLE !== "sem-pasta") {
  const saida = resto.find((a) => a.startsWith("--out-dir=")).split("=")[1];
  mkdirSync(saida, { recursive: true });
  if (process.env.BUNDLE !== "vazio") writeFileSync(join(saida, "bundle.js"), "ok");
  if (process.env.BUNDLE === "inteiro") writeFileSync(join(saida, "index.html"), "ok");
}
"""

# Some com o `index.html` no instante em que a pasta é publicada.
_SOME_AO_PUBLICAR = """
import fs, { rmSync } from "node:fs";
import { syncBuiltinESMExports } from "node:module";
import { join } from "node:path";
const mover = fs.renameSync;
fs.renameSync = (de, para) => {
  mover(de, para);
  rmSync(join(para, "index.html"), { force: true });
};
syncBuiltinESMExports();
"""


@pytest.fixture
def gerar(tmp_path: Path):
    """O gerador de verdade com um `npx` falso: devolve o código, a saída e os comandos."""
    bin_falso = tmp_path / "bin"
    bin_falso.mkdir()
    falso = bin_falso / "npx-falso.mjs"
    falso.write_text(_NPX_FALSO, encoding="utf-8")
    (bin_falso / "npx.cmd").write_text(f'@node "{falso}" %*\n', encoding="utf-8")
    (bin_falso / "npx").write_text(f'#!/bin/sh\nexec node "{falso}" "$@"\n', encoding="utf-8")
    (bin_falso / "npx").chmod(0o755)
    chamadas = tmp_path / "chamadas.txt"

    def _gerar(bundle: str, *opcoes_do_node: str) -> tuple[int, str, list[str]]:
        chamadas.write_text("", encoding="utf-8")
        fim = subprocess.run(
            [
                "node",
                *opcoes_do_node,
                str(psp._GEN_SCRIPT),
                str(tmp_path / "x.png"),
                "",
                str(_pacote(tmp_path)),
            ],
            cwd=psp._REPO_ROOT,
            env={
                **os.environ,
                "PATH": f"{bin_falso}{os.pathsep}{os.environ['PATH']}",
                "CHAMADAS": str(chamadas),
                "BUNDLE": bundle,
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        return fim.returncode, fim.stdout, chamadas.read_text(encoding="utf-8").split()

    return _gerar


def _pacote(tmp_path: Path) -> Path:
    return tmp_path / "pacotes" / "fp-atual"


@pytest.mark.parametrize("bundle", ["vazio", "sem-o-index", "sem-pasta"])
def test_bundle_que_sai_com_zero_sem_o_index_nao_e_publicado_nem_usado(gerar, tmp_path, bundle):
    codigo, saida, chamadas = gerar(bundle)

    assert codigo != 0
    assert chamadas == ["bundle"], "o still não pode rodar sobre um pacote incompleto"
    assert "index.html" in saida
    assert "palco-short-entry.tsx" in saida
    assert list((tmp_path / "pacotes").iterdir()) == [], "nem o pacote, nem a sobra dele"


def test_depois_da_falha_a_geracao_seguinte_monta_o_pacote_de_novo(gerar, tmp_path):
    gerar("vazio")

    codigo, _, chamadas = gerar("inteiro")

    assert (codigo, chamadas) == (0, ["bundle", "still"])
    assert (_pacote(tmp_path) / "index.html").exists()


def test_o_pacote_quebrado_de_antes_da_correcao_e_trocado(gerar, tmp_path):
    """A pasta vazia que uma versão anterior publicou continua no disco do operador."""
    _pacote(tmp_path).mkdir(parents=True)

    codigo, _, chamadas = gerar("inteiro")

    assert (codigo, chamadas) == (0, ["bundle", "still"])
    assert (_pacote(tmp_path) / "index.html").exists()


def test_o_index_que_some_depois_de_publicar_da_o_motivo_verdadeiro(gerar, tmp_path):
    some = tmp_path / "some.mjs"
    some.write_text(_SOME_AO_PUBLICAR, encoding="utf-8")

    codigo, saida, chamadas = gerar("inteiro", "--import", some.as_uri())

    assert codigo != 0
    assert chamadas == ["bundle"]
    assert "index.html" in saida
