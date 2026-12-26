"""O script do Chrome do Remotion segue o caminho que o Remotion informa.

A 4.0.551 passou a guardar o navegador numa pasta por versão. O script fixava a
pasta antiga: baixava, não achava o `.exe` e o `dev.ps1` abortava a subida.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
NOME = "garantir-chrome-do-remotion.cjs"

# O Remotion de mentira: o navegador vale enquanto o VERSION existir, como no de
# verdade. "Baixar" de novo troca o executável pelo do próprio Node, que responde
# a `--version`.
REMOTION_FALSO = """
const fs = require("node:fs"), path = require("node:path");
const { cenario } = require("./cenario.json");
const versao = path.join(__dirname, "158.0-remotion-v3");
const quebrado = path.join(versao, "win64", "chrome-headless-shell-win64", "chrome-headless-shell.exe");
exports.ensureBrowser = async () => {
  fs.appendFileSync(path.join(__dirname, "chamadas"), "x");
  if (cenario === "sem-rede") throw new Error("Could not download");
  if (cenario === "sadio") return { type: "local-puppeteer-browser", path: process.execPath };
  const marca = path.join(versao, "VERSION");
  const primeira = !fs.existsSync(versao);
  if (!primeira && !fs.existsSync(marca) && cenario === "conserta")
    return { type: "local-puppeteer-browser", path: process.execPath };
  fs.mkdirSync(path.dirname(quebrado), { recursive: true });
  fs.writeFileSync(quebrado, "");
  fs.writeFileSync(marca, "158.0-remotion-v3");
  return { type: "local-puppeteer-browser", path: quebrado };
};
"""


@pytest.fixture
def checkout(tmp_path):
    # Acento e espaço de propósito: o caminho do operador pode ter os dois.
    raiz = tmp_path / "Área de trabalho"
    (raiz / "bin").mkdir(parents=True)
    for arquivo in (NOME, "ensure-remotion-browser.ps1"):
        if (RAIZ / "bin" / arquivo).exists():
            shutil.copy(RAIZ / "bin" / arquivo, raiz / "bin")
    pacote = raiz / "video-renderer" / "node_modules" / "@remotion" / "renderer"
    pacote.mkdir(parents=True)
    (raiz / "video-renderer" / "package.json").write_text("{}")
    (pacote / "index.js").write_text(REMOTION_FALSO)
    return raiz, pacote


def _rodar(comando):
    return subprocess.run(
        comando, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60
    )


def _garantir(checkout, cenario):
    raiz, pacote = checkout
    (pacote / "cenario.json").write_text(json.dumps({"cenario": cenario}))
    resultado = _rodar(["node", str(raiz / "bin" / NOME)])
    chamadas = pacote / "chamadas"
    return resultado, len(chamadas.read_text()) if chamadas.exists() else 0


def test_aceita_o_chrome_que_o_remotion_aponta(checkout):
    resultado, chamadas = _garantir(checkout, "sadio")

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert chamadas == 1


def test_chrome_que_nao_abre_e_baixado_de_novo_uma_vez(checkout):
    resultado, chamadas = _garantir(checkout, "conserta")

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert chamadas == 2


@pytest.mark.parametrize(("cenario", "tentativas"), [("nunca-abre", 2), ("sem-rede", 1)])
def test_falha_sai_com_erro_e_diz_o_motivo(checkout, cenario, tentativas):
    resultado, chamadas = _garantir(checkout, cenario)

    assert resultado.returncode == 1
    assert "ERRO" in resultado.stderr
    assert chamadas == tentativas


@pytest.mark.skipif(sys.platform != "win32", reason="o ps1 só roda no Windows")
@pytest.mark.parametrize(("cenario", "saida"), [("sadio", 0), ("nunca-abre", 1)])
def test_o_ps1_que_o_dev_chama_devolve_a_saida_do_script(checkout, cenario, saida):
    raiz, pacote = checkout
    (pacote / "cenario.json").write_text(json.dumps({"cenario": cenario}))

    ps1 = raiz / "bin" / "ensure-remotion-browser.ps1"
    resultado = _rodar(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1)]
    )

    assert resultado.returncode == saida, resultado.stdout + resultado.stderr
