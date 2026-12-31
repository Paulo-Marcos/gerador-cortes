"""O backup salva a instalação de onde roda, e nunca devolve um pacote sem dados.

A origem padrão era `C:/PRD/gerador-cortes`, e a PROD mora em outro disco: sem
`--origem`, o backup não salvava os dados dela.
"""

import shutil
import sqlite3
import subprocess
import sys
import zipfile
from contextlib import closing
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "backup-prod.py"


def _instalacao(raiz: Path) -> Path:
    """Uma instalação com o script dentro, como a PROD, ainda sem dados."""
    (raiz / "bin").mkdir(parents=True)
    shutil.copy(SCRIPT, raiz / "bin" / SCRIPT.name)
    return raiz


def _com_dados(raiz: Path, marca: str) -> Path:
    pasta = raiz / "instance" / "channels" / "seucanal" / "projetos"
    pasta.mkdir(parents=True)
    with closing(sqlite3.connect(pasta / "projetos.db")) as banco, banco:
        banco.execute("CREATE TABLE marca (valor TEXT)")
        banco.execute("INSERT INTO marca VALUES (?)", (marca,))
    return raiz


def _rodar(instalacao: Path, cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(instalacao / "bin" / SCRIPT.name), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _marca_no_pacote(destino: Path, tmp: Path) -> str:
    [pacote] = destino.glob("*.zip")
    with zipfile.ZipFile(pacote) as z:
        banco = z.extract("channels/seucanal/projetos/projetos.db", tmp / "extraido")
    with closing(sqlite3.connect(banco)) as aberto:
        return aberto.execute("SELECT valor FROM marca").fetchone()[0]


def test_sem_origem_salva_a_instalacao_de_onde_o_script_roda(tmp_path):
    prod = _com_dados(_instalacao(tmp_path / "PRD" / "gerador-cortes"), "da-prod")
    (prod / ".git").mkdir()  # clone comum: aqui o `.git` é pasta, e não barra
    destino = tmp_path / "backups"

    # De outra pasta: quem decide é o lugar do script, não o diretório atual.
    feito = _rodar(prod, tmp_path, "--destino", str(destino))

    assert feito.returncode == 0, feito.stderr
    assert str(prod.resolve()) in feito.stdout
    assert _marca_no_pacote(destino, tmp_path) == "da-prod"


def test_origem_informada_vence_a_do_script(tmp_path):
    dev = _com_dados(_instalacao(tmp_path / "DEV"), "do-dev")
    (dev / "dev.ports.local.ps1").touch()
    prod = _com_dados(tmp_path / "PRD", "da-prod")
    destino = tmp_path / "backups"

    feito = _rodar(dev, tmp_path, "--origem", str(prod), "--destino", str(destino))

    assert feito.returncode == 0, feito.stderr
    assert _marca_no_pacote(destino, tmp_path) == "da-prod"


# No worktree o `.git` é um arquivo que aponta para o repositório principal, e o
# `dev.ports.local.ps1`, fora do git, não nasce com ele.
@pytest.mark.parametrize("marca", ["dev.ports.local.ps1", ".git"])
def test_checkout_de_desenvolvimento_nao_se_passa_pela_prod(tmp_path, marca):
    # O pacote se chama cutcut-prod-<data>: rodado do DEV, sobrescreveria o da PROD.
    dev = _com_dados(_instalacao(tmp_path / "DEV"), "do-dev")
    (dev / marca).touch()
    destino = tmp_path / "backups"

    feito = _rodar(dev, tmp_path, "--destino", str(destino))

    assert feito.returncode != 0
    assert "--origem" in feito.stderr
    assert not destino.exists()


def _sem_instance(raiz: Path) -> None:
    pass


def _instance_vazia(raiz: Path) -> None:
    (raiz / "instance").mkdir()


def _so_pastas_de_canal(raiz: Path) -> None:
    (raiz / "instance" / "channels" / "seucanal" / "assets").mkdir(parents=True)


def _banco_de_zero_bytes(raiz: Path) -> None:
    (raiz / "instance").mkdir()
    (raiz / "instance" / "settings.db").touch()


@pytest.mark.parametrize(
    "preparar", [_sem_instance, _instance_vazia, _so_pastas_de_canal, _banco_de_zero_bytes]
)
def test_origem_sem_dados_falha_e_nao_toca_no_pacote_que_ja_existe(tmp_path, preparar):
    origem = _instalacao(tmp_path / "vazia")
    preparar(origem)
    destino = tmp_path / "backups"
    boa = _com_dados(_instalacao(tmp_path / "PRD"), "da-prod")
    assert _rodar(boa, tmp_path, "--destino", str(destino)).returncode == 0

    feito = _rodar(origem, tmp_path, "--destino", str(destino))

    assert feito.returncode != 0
    assert "FALHA" in feito.stderr
    assert str(origem.resolve()) in feito.stderr
    assert _marca_no_pacote(destino, tmp_path) == "da-prod"
