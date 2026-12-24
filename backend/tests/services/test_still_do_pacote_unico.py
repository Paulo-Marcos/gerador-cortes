"""A capa do TikTok sai do pacote do Remotion já montado, como os dois palcos.

O `gen-capa-tiktok.mjs` empacotava o entry a cada capa. O cache do webpack só
aliviava as seguidas: empacotar outro entry o apaga, e a capa seguinte pagava a
conta inteira. A regra do pacote mora em `remotion_still`, a mesma para
os três geradores.
"""

import asyncio
import json
import re
import shutil
import subprocess
from pathlib import Path

import app.services.capa_tiktok as ct
import app.services.palco_short_png as psp
import app.services.youtube_palco as yp
import pytest
from app.core import process_runner
from app.services import remotion_still


@pytest.fixture
def renderer(monkeypatch, tmp_path):
    """Um renderer de mentira com a impressão digital de verdade."""
    raiz = tmp_path / "video-renderer"
    (raiz / "src").mkdir(parents=True)
    (raiz / "src" / "capa.tsx").write_text("v1", encoding="utf-8")
    (raiz / "theme.config.json").write_text('{"cor": 1}', encoding="utf-8")
    monkeypatch.setattr(remotion_still, "_RENDERER_DIR", raiz)
    return raiz


@pytest.fixture
def node(monkeypatch):
    """Node falso: monta o pacote se falta, escreve o PNG e anota cada chamada."""

    class _Node:
        def __init__(self) -> None:
            self.empacotou: list[bool] = []
            self.pacotes: list[Path] = []
            self.ao_empacotar = lambda: None

        async def rodar(self, argumentos, *, cwd, timeout):
            pacote = Path(argumentos[4])
            falta = not (pacote / "index.html").exists()
            self.empacotou.append(falta)
            self.pacotes.append(pacote)
            await asyncio.sleep(0.02)
            if falta:
                pacote.mkdir(parents=True, exist_ok=True)
                (pacote / "index.html").write_text("ok", encoding="utf-8")
                self.ao_empacotar()
            Path(argumentos[2]).write_bytes(b"png")
            return process_runner.Resultado(0, "ok")

    falso = _Node()
    monkeypatch.setattr(process_runner, "rodar", falso.rodar)
    return falso


@pytest.mark.asyncio
async def test_a_segunda_capa_reaproveita_o_pacote_da_primeira(renderer, node, tmp_path):
    await ct._rasterizar(tmp_path / "a.png", {"etiqueta": "A"})
    await ct._rasterizar(tmp_path / "b.png", {"etiqueta": "B"})

    assert node.empacotou == [True, False]
    assert node.pacotes[0].parent == renderer / ".bundle-cache-capa"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "arquivo",
    ["src/capa.tsx", "theme.config.json", "public/mascote/pose.png", "package-lock.json"],
)
async def test_mudou_o_renderer_ou_o_canal_monta_pacote_novo(renderer, node, tmp_path, arquivo):
    await ct._rasterizar(tmp_path / "a.png", {})
    (renderer / arquivo).parent.mkdir(parents=True, exist_ok=True)
    (renderer / arquivo).write_text("outro conteudo", encoding="utf-8")
    await ct._rasterizar(tmp_path / "b.png", {})

    assert node.empacotou == [True, True]
    assert node.pacotes[0] != node.pacotes[1]


@pytest.mark.asyncio
async def test_capas_simultaneas_sem_pacote_so_uma_empacota(renderer, node, tmp_path):
    await asyncio.gather(*[ct._rasterizar(tmp_path / f"{i}.png", {}) for i in range(3)])

    assert node.empacotou == [True, False, False]
    assert all((tmp_path / f"{i}.png").exists() for i in range(3))


@pytest.mark.asyncio
async def test_canal_trocado_no_meio_do_empacotamento_nao_deixa_pacote_valendo(
    renderer, node, tmp_path
):
    """O conteúdo pode ser o do canal novo sob o nome do antigo: não vale de cache."""
    tema = renderer / "theme.config.json"
    antes = tema.read_text(encoding="utf-8")
    node.ao_empacotar = lambda: tema.write_text('{"cor": 2}', encoding="utf-8")
    await ct._rasterizar(tmp_path / "a.png", {})

    node.ao_empacotar = lambda: None
    tema.write_text(antes, encoding="utf-8")
    await ct._rasterizar(tmp_path / "b.png", {})

    assert node.pacotes[0] == node.pacotes[1]
    assert node.empacotou == [True, True]


@pytest.mark.asyncio
async def test_geradores_diferentes_nao_esperam_a_vez_um_do_outro(tmp_path, monkeypatch):
    """Capa e palco empacotam entries diferentes: um não fica na fila do outro."""
    os_dois_dentro = asyncio.Event()
    dentro = 0

    async def _rodar(argumentos, *, cwd, timeout):
        nonlocal dentro
        dentro += 1
        if dentro == 2:
            os_dois_dentro.set()
        await asyncio.wait_for(os_dois_dentro.wait(), 5)
        return process_runner.Resultado(0, "ok")

    monkeypatch.setattr(process_runner, "rodar", _rodar)

    async def _gerar(pasta: str):
        async def _achar():
            return tmp_path / pasta / "fp"

        return await remotion_still.rodar_do_pacote(
            ["node", "gen.mjs", "x.png", "p.json"],
            achar_pacote=_achar,
            cwd=tmp_path,
            timeout=1,
            timeout_empacotando=2,
        )

    assert await asyncio.gather(_gerar("capa"), _gerar("palco")) == [(0, "ok"), (0, "ok")]


def test_nada_do_que_a_capa_importa_le_a_pasta_public():
    """O pacote da capa sai sem `public/`: um `staticFile` aqui daria 404 no PNG."""
    fonte = ct._REPO_ROOT / "video-renderer" / "src"
    fila, vistos = [fonte / "youtube-bg" / "capa-tiktok-entry.tsx"], set()
    while fila:
        arquivo = fila.pop()
        if arquivo in vistos:
            continue
        vistos.add(arquivo)
        texto = arquivo.read_text(encoding="utf-8")
        assert not re.search(r"\bstaticFile\s*\(", texto), f"{arquivo.name} le de public/"
        for alvo in re.findall(r"""(?:from|import)\s*\(?["'](\.[^"']+)["']""", texto):
            base = (arquivo.parent / alvo).resolve()
            candidatos = [base, *(base.with_name(base.name + ext) for ext in (".ts", ".tsx"))]
            achado = next((c for c in candidatos if c.is_file()), None)
            assert achado, f"import nao resolvido: {alvo} em {arquivo.name}"
            if achado.suffix in {".ts", ".tsx"}:
                fila.append(achado)
    assert {"capa-tiktok.tsx", "capa-tiktok-limpa.tsx", "chrome.tsx"} <= {a.name for a in vistos}


# ─── O gerador de verdade ───

_PROPS_DA_CAPA = {
    "fundo": "hud-forte",
    "etiqueta": "JURO",
    "selo": "@c",
    "frameDataUri": "",
    "faixas": {
        "etiqueta": {"x": 50, "y": 288, "w": 980, "h": 200},
        "frame": {"x": 130, "y": 512, "w": 819, "h": 1024},
        "selo": {"x": 50, "y": 1560, "w": 980, "h": 72},
    },
}


@pytest.mark.integration  # sobe o Remotion de verdade (D-751)
@pytest.mark.parametrize("estilo", ["atual", "limpo"])
def test_a_capa_do_pacote_e_igual_a_do_entry_cru(tmp_path: Path, estilo: str):
    if not (ct._REPO_ROOT / "video-renderer" / "node_modules").exists():
        pytest.skip("renderer sem node_modules")
    props = tmp_path / "props.json"
    props.write_text(json.dumps({**_PROPS_DA_CAPA, "estilo": estilo}), encoding="utf-8")

    def _gerar(nome: str, *pacote: str) -> bytes:
        destino = tmp_path / nome
        subprocess.run(
            ["node", str(ct._GEN_SCRIPT), str(destino), str(props), *pacote],
            cwd=ct._REPO_ROOT,
            check=True,
            timeout=900,
        )
        return destino.read_bytes()

    pacote = str(tmp_path / "pacotes" / "fp")
    do_entry = _gerar("entry.png")

    assert _gerar("montando.png", pacote) == do_entry
    assert _gerar("reaproveitando.png", pacote) == do_entry
    # O mascote do canal (~160 MB) não vai junto: a capa não o usa.
    assert not [p for p in (Path(pacote) / "public").rglob("*") if p.is_file()]


@pytest.mark.integration  # sobe o node de verdade (D-751)
@pytest.mark.skipif(shutil.which("node") is None, reason="sem node")
@pytest.mark.parametrize("servico", [ct, psp, yp], ids=["capa", "short", "youtube"])
def test_a_falha_do_remotion_chega_a_saida_do_gerador(tmp_path: Path, servico):
    """D-529: o log do backend precisa do motivo, não só do código de saída."""
    pacote = tmp_path / "pacote"
    pacote.mkdir()
    (pacote / "index.html").write_text("nao e um pacote do Remotion", encoding="utf-8")

    resultado = subprocess.run(
        ["node", str(servico._GEN_SCRIPT), str(tmp_path / "x.png"), "", str(pacote)],
        cwd=ct._REPO_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        timeout=300,
    )

    assert resultado.returncode != 0
    assert "Command failed" not in resultado.stdout
    assert len(resultado.stdout.strip().splitlines()) > 1
