"""Dois processos montam o mesmo pacote do `remotion still` sem se atrapalhar.

O `asyncio.Lock` do backend só põe em fila quem está no mesmo processo. Com o pytest em
quatro processos, dois `node` montavam o pacote da capa juntos, e o CI caiu com ENOENT no
`bundle.js`: quem terminava em segundo apagava o pacote que o primeiro estava lendo.

Os `node` são de verdade; só o `npx remotion` é de mentira, para combinar a ordem.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"

pytestmark = [
    pytest.mark.integration,  # sobe o node de verdade (D-751)
    pytest.mark.skipif(shutil.which("node") is None, reason="sem node"),
]

# Cada processo avisa em que passo está criando um arquivo em SINAIS, e espera o do outro.
_NPX_FALSO = """
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
const [, comando, ...resto] = process.argv.slice(2);
const { PAPEL, CENARIO, SINAIS } = process.env;
const avisar = (sinal) => writeFileSync(join(SINAIS, sinal), "");
const esperar = (sinal) => {
  const limite = Date.now() + 30_000;
  while (!existsSync(join(SINAIS, sinal))) {
    if (Date.now() > limite) throw new Error(`${PAPEL} cansou de esperar ${sinal}`);
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 20);
  }
};
if (comando === "bundle") {
  const saida = resto.find((a) => a.startsWith("--out-dir=")).split("=")[1];
  mkdirSync(saida, { recursive: true });
  avisar(`${PAPEL}-montando`);
  if (PAPEL === "primeiro") esperar("segundo-montando");
  if (PAPEL === "segundo") esperar(CENARIO === "lendo" ? "primeiro-lendo" : "primeiro-acabou");
  writeFileSync(join(saida, "bundle.js"), `montado pelo ${PAPEL}`);
  writeFileSync(join(saida, "index.html"), "ok");
} else {
  const lido = () => readFileSync(join(resto[0], "bundle.js"), "utf-8");
  const antes = lido();
  avisar(`${PAPEL}-lendo`);
  if (PAPEL === "primeiro" && CENARIO === "lendo") esperar("segundo-lendo");
  if (lido() !== antes) throw new Error("trocaram o pacote durante a leitura");
}
"""


@pytest.fixture
def gerar(tmp_path):
    """Sobe os geradores da capa ao mesmo tempo e devolve a saída de cada um."""
    repo, sinais, bin_falso = (tmp_path / n for n in ("repo", "sinais", "bin"))
    shutil.copytree(_SCRIPTS, repo / "scripts")
    (repo / "video-renderer").mkdir()
    sinais.mkdir()
    bin_falso.mkdir()
    falso = bin_falso / "npx-falso.mjs"
    falso.write_text(_NPX_FALSO, encoding="utf-8")
    (bin_falso / "npx.cmd").write_text(f'@node "{falso}" %*\n', encoding="utf-8")
    (bin_falso / "npx").write_text(f'#!/bin/sh\nexec node "{falso}" "$@"\n', encoding="utf-8")
    (bin_falso / "npx").chmod(0o755)
    pacote = tmp_path / "pacotes" / "fp-atual"

    def _subir(papel: str, cenario: str) -> subprocess.Popen:
        return subprocess.Popen(
            [
                "node",
                str(repo / "scripts" / "gen-capa-tiktok.mjs"),
                str(tmp_path / f"{papel}.png"),
                "",
                str(pacote),
            ],
            cwd=repo,
            env={
                **os.environ,
                "PATH": f"{bin_falso}{os.pathsep}{os.environ['PATH']}",
                "PAPEL": papel,
                "CENARIO": cenario,
                "SINAIS": str(sinais),
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    def _rodar(cenario: str, papeis=("primeiro", "segundo")) -> dict[str, tuple[int, str]]:
        processos = {p: _subir(p, cenario) for p in papeis}
        try:
            fim = {}
            for papel, processo in processos.items():
                saida, _ = processo.communicate(timeout=60)
                fim[papel] = (processo.returncode, saida)
                (sinais / f"{papel}-acabou").touch()
            return fim
        finally:
            for processo in processos.values():
                if processo.poll() is None:
                    processo.kill()
                    processo.wait(timeout=10)

    _rodar.pacote = pacote
    return _rodar


@pytest.mark.parametrize(
    "cenario",
    ["lendo", "acabou"],
    ids=[
        "o-segundo-termina-com-o-primeiro-lendo",
        "o-primeiro-faz-a-faxina-com-o-segundo-montando",
    ],
)
def test_dois_processos_montam_o_mesmo_pacote_e_os_dois_terminam(gerar, cenario):
    fim = gerar(cenario)

    assert [codigo for codigo, _ in fim.values()] == [0, 0], fim
    pacote = gerar.pacote
    assert (pacote / "bundle.js").read_text(encoding="utf-8") == "montado pelo primeiro"
    assert [p.name for p in pacote.parent.iterdir()] == ["fp-atual"], "sobrou pasta temporária"


def test_pacote_quebrado_no_lugar_da_versao_e_trocado_pelo_novo(gerar):
    gerar.pacote.mkdir(parents=True)
    (gerar.pacote / "resto.js").write_text("sem index.html", encoding="utf-8")

    fim = gerar("sem-vizinho", papeis=("sozinho",))

    assert fim["sozinho"][0] == 0, fim
    assert sorted(p.name for p in gerar.pacote.iterdir()) == ["bundle.js", "index.html"]
    assert [p.name for p in gerar.pacote.parent.iterdir()] == ["fp-atual"]


def test_a_faxina_aguenta_uma_pasta_que_some_depois_de_listada(gerar):
    """O atalho quebrado faz o papel: aparece na lista, mas não há pasta atrás dele."""
    gerar.pacote.parent.mkdir()
    try:
        (gerar.pacote.parent / "sumiu").symlink_to(gerar.pacote.parent / "nada")
    except OSError:
        pytest.skip("criar atalho no Windows pede privilégio")

    fim = gerar("sem-vizinho", papeis=("sozinho",))

    assert fim["sozinho"][0] == 0, fim
