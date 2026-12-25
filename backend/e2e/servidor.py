"""O backend de verdade, sobre uma instância temporária com o canal inventado.

    python -m e2e.servidor --porta 8297 --pasta <pasta vazia> [--sem-dados]

A troca da raiz da instância é a mesma do `tests/conftest.py` (D-760): o
`instance/` do checkout pode ser o canal de verdade, e aqui se grava banco. Vem
antes de qualquer outro import de `app`, que abre o banco ao ser importado.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
from pathlib import Path

CANAL = "canal-de-teste"
_EXEMPLO = Path(__file__).resolve().parents[2] / "examples" / "instance.example"


def _isolar(pasta: Path) -> Path:
    """Aponta o app para `pasta/instance` e desliga tudo o que sairia da máquina."""
    instancia = pasta / "instance"
    projetos = instancia / "channels" / CANAL / "projetos"
    shutil.copytree(_EXEMPLO, projetos.parent)
    projetos.mkdir(exist_ok=True)
    (instancia / "active-channel").write_text(CANAL, encoding="utf-8")
    # Vazio já é um SQLite válido, e é a presença dele que faz o app usar a pasta do canal.
    (projetos / "projetos.db").touch()

    # A tela dispara IA sozinha no gesto do fluxo: sem isto a suíte gastaria a assinatura.
    os.environ["CLAUDE_CLI_ENABLED"] = "false"
    os.environ["CLAUDE_CLI_PATH"] = os.environ["AGY_CLI_PATH"] = str(pasta / "nao-existe")
    os.environ["GEMINI_API_KEY"] = os.environ["YOUTUBE_API_KEY"] = ""
    os.environ["IA_ANTHROPIC_API_KEY"] = os.environ["HUGGINGFACE_TOKEN"] = ""
    # Quem abre este servidor à mão pode clicar em publicar.
    os.environ["INSTAGRAM_ACCESS_TOKEN"] = ""

    from app.core import channel_paths

    channel_paths._instance_root = lambda: instancia

    # Estes dois guardam a própria raiz em vez de perguntar ao `channel_paths`.
    from app.services import channels
    from app.services.canal import channel_layout_migration

    channel_layout_migration._REPO_ROOT = channels._REPO_ROOT = pasta
    return projetos


async def _semear(projetos: Path) -> None:
    from app.database import AsyncSessionLocal, engine, init_db

    from e2e import dados

    await init_db()
    async with AsyncSessionLocal() as db:
        await dados.gravar_banco(db)
    # O uvicorn abre outro laço de eventos: conexão deste não pode sobrar no pool.
    await engine.dispose()
    await asyncio.to_thread(dados.gravar_midia, projetos)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--porta", type=int, required=True)
    parser.add_argument("--pasta", type=Path, required=True)
    parser.add_argument("--sem-dados", action="store_true", help="o canal recém-criado, vazio")
    args = parser.parse_args()

    projetos = _isolar(args.pasta.resolve())

    import uvicorn
    from app.config import settings
    from app.main import app

    if not Path(settings.projetos_dir).resolve().is_relative_to(args.pasta.resolve()):
        raise SystemExit(f"O app não ficou isolado: projetos em {settings.projetos_dir}")
    if not args.sem_dados:
        asyncio.run(_semear(projetos))
    uvicorn.run(app, host="127.0.0.1", port=args.porta, log_level="warning")


if __name__ == "__main__":
    main()
