"""A troca e a faxina dos pacotes do `remotion still` quando outro processo mexe junto.

Cada caso depende de um instante que não dá para combinar entre dois processos: por isso
o `node` de verdade roda com um calço em `node:fs`, que faz a parte do vizinho na hora certa.
"""

import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
_HORA = 3600

pytestmark = [
    pytest.mark.integration,  # sobe o node de verdade (D-751)
    pytest.mark.skipif(shutil.which("node") is None, reason="sem node"),
]

_NPX_FALSO = """
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
const [, comando, ...resto] = process.argv.slice(2);
if (comando === "bundle") {
  const saida = resto.find((a) => a.startsWith("--out-dir=")).split("=")[1];
  mkdirSync(saida, { recursive: true });
  writeFileSync(join(saida, "bundle.js"), "montado por mim");
  writeFileSync(join(saida, "index.html"), "ok");
}
"""

_CALCO = """
import fs from "node:fs";
import { syncBuiltinESMExports } from "node:module";
import { basename, join } from "node:path";
const { rename, stat } = { rename: fs.renameSync, stat: fs.statSync };
const recusar = (codigo) => { throw Object.assign(new Error(codigo), { code: codigo }); };
const caso = process.env.CASO;
let publicou = false;
fs.renameSync = (de, para) => {
  if (caso === "em-uso" && basename(de) === "fp-velho") recusar("EPERM");
  if (caso === "vizinho-publica" && basename(de) === "fp-atual" && !publicou) {
    publicou = true;
    fs.rmSync(de, { recursive: true });
    fs.mkdirSync(de);
    fs.writeFileSync(join(de, "bundle.js"), "montado pelo vizinho");
    fs.writeFileSync(join(de, "index.html"), "ok");
  }
  return rename(de, para);
};
fs.statSync = (alvo, opcoes) => {
  if (caso === "saindo" && basename(alvo) === "fp-velho") recusar("EPERM");
  return stat(alvo, opcoes);
};
syncBuiltinESMExports();
"""


@pytest.fixture
def pacotes(tmp_path) -> Path:
    pasta = tmp_path / "pacotes"
    pasta.mkdir()
    return pasta


@pytest.fixture
def gerar(tmp_path, pacotes):
    """Roda o gerador da capa para `fp-atual`, com o vizinho fazendo o papel de `caso`."""
    repo, bin_falso = tmp_path / "repo", tmp_path / "bin"
    shutil.copytree(_SCRIPTS, repo / "scripts")
    (repo / "video-renderer").mkdir()
    bin_falso.mkdir()
    falso, calco = bin_falso / "npx-falso.mjs", tmp_path / "calco.mjs"
    falso.write_text(_NPX_FALSO, encoding="utf-8")
    calco.write_text(_CALCO, encoding="utf-8")
    (bin_falso / "npx.cmd").write_text(f'@node "{falso}" %*\n', encoding="utf-8")
    (bin_falso / "npx").write_text(f'#!/bin/sh\nexec node "{falso}" "$@"\n', encoding="utf-8")
    (bin_falso / "npx").chmod(0o755)

    def _gerar(caso: str = "") -> None:
        script = repo / "scripts" / "gen-capa-tiktok.mjs"
        destino = pacotes / "fp-atual"
        fim = subprocess.run(
            ["node", "--import", calco.as_uri(), script, tmp_path / "x.png", "", destino],
            cwd=repo,
            env={
                **os.environ,
                "PATH": f"{bin_falso}{os.pathsep}{os.environ['PATH']}",
                "CASO": caso,
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        assert fim.returncode == 0, fim.stdout

    return _gerar


def _pacote(pasta: Path, *, horas: float, arquivos=("bundle.js", "index.html")) -> Path:
    pasta.mkdir()
    for nome in arquivos:
        (pasta / nome).write_text("antigo", encoding="utf-8")
    quando = time.time() - horas * _HORA
    os.utime(pasta, (quando, quando))
    return pasta


def _nomes(pasta: Path) -> list[str]:
    return sorted(p.name for p in pasta.iterdir())


def test_a_temporaria_velha_sai_e_a_nova_fica(gerar, pacotes):
    _pacote(pacotes / "x.tmp-1", horas=2)
    _pacote(pacotes / "y.tmp-2", horas=0.5)

    gerar()

    assert _nomes(pacotes) == ["fp-atual", "y.tmp-2"]


def test_vizinho_publica_enquanto_o_pacote_quebrado_sai_da_frente(gerar, pacotes):
    """O pacote que ele acabou de pôr no lugar volta e vale: há quem o esteja lendo."""
    _pacote(pacotes / "fp-atual", horas=0, arquivos=["resto.js"])

    gerar("vizinho-publica")

    assert (pacotes / "fp-atual" / "bundle.js").read_text("utf-8") == "montado pelo vizinho"
    assert _nomes(pacotes) == ["fp-atual"]


def test_pasta_em_exclusao_que_recusa_a_leitura_nao_derruba_o_png(gerar, pacotes):
    _pacote(pacotes / "fp-anterior", horas=1)
    _pacote(pacotes / "fp-velho", horas=2)

    gerar("saindo")

    assert "fp-atual" in _nomes(pacotes)


def test_pacote_antigo_em_uso_fica_inteiro(gerar, pacotes):
    """O Windows recusa mover pasta em uso. Apagar arquivo por arquivo o deixaria pela
    metade, com o `index.html` ainda dizendo que está pronto."""
    _pacote(pacotes / "fp-anterior", horas=1)
    velho = _pacote(pacotes / "fp-velho", horas=2)

    gerar("em-uso")

    assert _nomes(velho) == ["bundle.js", "index.html"]


def test_pacote_antigo_livre_sai_sem_deixar_resto(gerar, pacotes):
    _pacote(pacotes / "fp-anterior", horas=1)
    _pacote(pacotes / "fp-velho", horas=2)

    gerar()

    assert _nomes(pacotes) == ["fp-anterior", "fp-atual"]
