"""O frontend da PROD: compilado uma vez, servido por um processo leve (D-1297).

## Por que não o Vite

O `vite` de desenvolvimento ocupava de 0,3 a 1,2 GB na PROD para entregar o que
um build entrega igual: lá ninguém edita código, então o recarregamento a
quente não serve a ninguém. Este script troca o dev server por duas coisas:

- `compilar`: roda o `vite build` só quando o build ficou velho (um carimbo
  guarda o que o produziu) — a PROD puxa a `main` e o próximo início recompila;
- `servir`: um servidor HTTP da biblioteca padrão, na MESMA porta de antes.

## Por que a mesma porta, e não o FastAPI

A origem do app é `localhost:4300`. O navegador separa o `localStorage` por
origem, e o app guarda nele a fila global, os painéis e os atalhos; o app do
Edge também foi instalado nessa origem. Servir pelo backend (8000) zeraria tudo
isso — e mexeria no backend, que esta demanda não toca.

## As três raízes de um pedido

1. `frontend/dist` — o build;
2. `frontend/public` — o backend copia para lá as poses do mascote do canal
   ativo DURANTE o uso (`channel_assets_sync`). O build só leva o que existia
   quando rodou; o dev server servia a pasta viva, e este servidor também;
3. o `index.html`, para rota da SPA (`/projetos/abc`): caminho sem extensão que
   não é arquivo. Caminho com extensão que não existe é 404, não o app — um
   `.js` faltando que voltasse HTML quebraria com erro enganoso.

Uso:
    python bin/frontend_prd.py compilar --api-url http://localhost:8000/api
    python bin/frontend_prd.py servir --porta 4300
"""

from __future__ import annotations

import argparse
import hashlib
import mimetypes
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

RAIZ_DO_REPO = Path(__file__).resolve().parents[1]
FRONTEND = RAIZ_DO_REPO / "frontend"
ARQUIVO_DO_CARIMBO = ".carimbo-prd"

# O que entra no build: se nada disto mudou, o build de ontem ainda vale.
_ENTRADAS_DO_BUILD = ("frontend", "video-renderer/src")
# Mesma regra do vite.config.ts: o mascote liga quando a pose padrão existe.
_POSES_DO_MASCOTE = ("mascote", "sapo")
_POSE_PADRAO = "sapo_pensativo.png"
# Um build frio desta app leva perto de um minuto; dez é folga para máquina
# carregada, não um valor que se espera atingir.
_TEMPO_DO_BUILD_S = 600
_TEMPO_DO_GIT_S = 30

# No Windows o `mimetypes` lê o registro, e há máquina em que `.js` vira
# `text/plain` — o navegador recusa módulo com esse tipo e a tela fica branca.
_TIPOS = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}
# Os arquivos de `assets/` levam o hash no nome: mudou o conteúdo, mudou o nome.
_CACHE_IMUTAVEL = "public, max-age=31536000, immutable"
_CACHE_REVALIDA = "no-cache"


# --- compilar ---------------------------------------------------------------


def _git(*args: str) -> str | None:
    """Saída de um comando git no repositório; None quando o git falha."""
    try:
        feito = subprocess.run(
            ["git", *args],
            cwd=RAIZ_DO_REPO,
            capture_output=True,
            text=True,
            timeout=_TEMPO_DO_GIT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return feito.stdout if feito.returncode == 0 else None


def mascote_habilitado(publico: Path) -> bool:
    """Se o build liga o mascote — a mesma pergunta que o vite.config.ts faz."""
    return any((publico / pasta / _POSE_PADRAO).exists() for pasta in _POSES_DO_MASCOTE)


def carimbo(api_url: str, publico: Path, git: Callable[..., str | None] = _git) -> str | None:
    """O que identifica um build: commit, edição local, URL da API e mascote.

    None quando o git não responde — sem saber o commit, o build sempre refaz.
    """
    cabeca = git("rev-parse", "HEAD")
    pendente = git("status", "--porcelain", "--", *_ENTRADAS_DO_BUILD)
    if cabeca is None or pendente is None:
        return None
    partes = [cabeca.strip(), pendente, api_url, str(mascote_habilitado(publico))]
    return hashlib.sha256("\n".join(partes).encode("utf-8")).hexdigest()


def precisa_compilar(dist: Path, atual: str | None) -> bool:
    """Compila quando falta o build, falta o carimbo ou ele é de outra entrada."""
    if atual is None or not (dist / "index.html").is_file():
        return True
    gravado = dist / ARQUIVO_DO_CARIMBO
    return not gravado.is_file() or gravado.read_text(encoding="utf-8").strip() != atual


def comando_do_build(frontend: Path) -> list[str]:
    """O `vite build` pelo node, sem shell e sem o `tsc` do `npm run build`.

    O `tsc --noEmit` é portão de qualidade e já passou no CI; na PROD só
    custaria tempo e memória a cada início depois de um pull.
    """
    node = shutil.which("node") or "node"
    return [node, str(frontend / "node_modules" / "vite" / "bin" / "vite.js"), "build"]


def compilar(
    api_url: str,
    forcar: bool = False,
    frontend: Path = FRONTEND,
    git: Callable[..., str | None] = _git,
    rodar: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> int:
    """Compila o frontend se o build ficou velho. Devolve o código de saída."""
    dist = frontend / "dist"
    atual = carimbo(api_url, frontend / "public", git)
    if not forcar and not precisa_compilar(dist, atual):
        sys.stdout.write("Frontend compilado em dia.\n")
        return 0

    sys.stdout.write("Compilando o frontend (vite build)...\n")
    sys.stdout.flush()
    ambiente = {**os.environ, "VITE_API_URL": api_url}
    try:
        feito = rodar(
            comando_do_build(frontend),
            cwd=frontend,
            env=ambiente,
            timeout=_TEMPO_DO_BUILD_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        sys.stderr.write(f"vite build passou de {_TEMPO_DO_BUILD_S}s e foi interrompido.\n")
        return 1
    if feito.returncode != 0:
        sys.stderr.write(f"vite build falhou (código {feito.returncode}).\n")
        return feito.returncode
    # Carimbo só depois do build bom: um build quebrado refaz no próximo início.
    if atual is not None:
        (dist / ARQUIVO_DO_CARIMBO).write_text(atual, encoding="utf-8")
    return 0


# --- servir -----------------------------------------------------------------


def _partes_seguras(caminho_url: str) -> list[str] | None:
    """Os segmentos do caminho pedido; None se ele tenta sair da raiz."""
    caminho = unquote(urlsplit(caminho_url).path)
    if "\x00" in caminho:
        return None
    partes = [p for p in caminho.replace("\\", "/").split("/") if p not in ("", ".")]
    if any(p == ".." or ":" in p for p in partes):
        return None
    return partes


def achar_arquivo(caminho_url: str, raizes: list[Path]) -> Path | None:
    """O primeiro arquivo que existe para o caminho, na ordem das raízes."""
    partes = _partes_seguras(caminho_url)
    if not partes:
        return None
    for raiz in raizes:
        candidato = raiz.joinpath(*partes)
        try:
            dentro = candidato.resolve().is_relative_to(raiz.resolve())
        except OSError:
            continue
        if dentro and candidato.is_file():
            return candidato
    return None


def escolher_resposta(caminho_url: str, dist: Path, publico: Path) -> Path | None:
    """Arquivo que responde ao pedido: o build, a pasta viva ou o app (SPA)."""
    arquivo = achar_arquivo(caminho_url, [dist, publico])
    if arquivo is not None:
        return arquivo
    partes = _partes_seguras(caminho_url)
    if partes is None:
        return None
    # Rota da SPA: sem extensão no último segmento. `/assets/x.js` faltando é 404.
    if not partes or "." not in partes[-1]:
        return dist / "index.html"
    return None


def tipo_do_arquivo(arquivo: Path) -> str:
    """Content-Type fixo para o que o navegador exige certo; o resto, o padrão."""
    sufixo = arquivo.suffix.lower()
    if sufixo in _TIPOS:
        return _TIPOS[sufixo]
    adivinhado, _ = mimetypes.guess_type(arquivo.name)
    return adivinhado or "application/octet-stream"


def cache_do_arquivo(arquivo: Path, dist: Path) -> str:
    """Imutável só para os arquivos com hash do build; o resto revalida."""
    try:
        relativo = arquivo.resolve().relative_to(dist.resolve())
    except ValueError:
        return _CACHE_REVALIDA
    return _CACHE_IMUTAVEL if relativo.parts[:1] == ("assets",) else _CACHE_REVALIDA


def criar_manipulador(dist: Path, publico: Path) -> type[BaseHTTPRequestHandler]:
    """A classe que atende os pedidos, presa às duas raízes."""

    class Manipulador(BaseHTTPRequestHandler):
        server_version = "CutCutFrontend"

        def _responder(self, com_corpo: bool) -> None:
            arquivo = escolher_resposta(self.path, dist, publico)
            if arquivo is None or not arquivo.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", tipo_do_arquivo(arquivo))
            self.send_header("Content-Length", str(arquivo.stat().st_size))
            self.send_header("Cache-Control", cache_do_arquivo(arquivo, dist))
            self.end_headers()
            if com_corpo:
                with arquivo.open("rb") as origem:
                    shutil.copyfileobj(origem, self.wfile)

        def do_GET(self) -> None:  # noqa: N802 — nome que o http.server exige
            self._responder(com_corpo=True)

        def do_HEAD(self) -> None:  # noqa: N802
            self._responder(com_corpo=False)

        def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
            # Um pedido por linha afogaria o console do dev.ps1; só erro aparece.
            try:
                erro = int(code) >= HTTPStatus.BAD_REQUEST
            except ValueError:
                erro = False
            if erro:
                super().log_request(code, size)

        def log_error(self, format: str, *args) -> None:  # noqa: A002
            # O `send_error` registra aqui E no log_request: uma linha basta.
            pass

    return Manipulador


class Servidor(ThreadingHTTPServer):
    # No Windows, SO_REUSEADDR deixa DOIS processos escutarem a mesma porta: o
    # segundo início não falharia e os pedidos se dividiriam entre eles. Sem a
    # opção, porta ocupada derruba o início com erro — como o `--strictPort`.
    allow_reuse_address = os.name != "nt"
    daemon_threads = True


def servir(porta: int, host: str = "127.0.0.1", frontend: Path = FRONTEND) -> int:
    dist = frontend / "dist"
    if not (dist / "index.html").is_file():
        sys.stderr.write(f"Sem build em {dist}. Rode antes: frontend_prd.py compilar\n")
        return 1
    servidor = Servidor((host, porta), criar_manipulador(dist, frontend / "public"))
    sys.stdout.write(f"Frontend compilado em http://localhost:{porta}\n")
    sys.stdout.flush()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="acao", required=True)
    p_compilar = sub.add_parser("compilar", help="vite build, só se o build ficou velho")
    p_compilar.add_argument("--api-url", required=True)
    p_compilar.add_argument("--forcar", action="store_true")
    p_servir = sub.add_parser("servir", help="serve o build e a pasta public")
    p_servir.add_argument("--porta", type=int, required=True)
    p_servir.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args(argv)
    if args.acao == "compilar":
        return compilar(args.api_url, forcar=args.forcar)
    return servir(args.porta, args.host)


if __name__ == "__main__":
    sys.exit(main())
