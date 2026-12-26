"""O mundo de fora da cadeia da análise (RN-61), de mentira: YouTube, faster-whisper e os
CLIs das duas IAs. Do lado de dentro tudo é o app de verdade: a API, o banco, a fila de
IA, o disjuntor, a junção e os trechos.

O CLI é trocado no ponto em que o processo abriria (`_run_sync`), como nos testes dele.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
import threading
from pathlib import Path

import httpx
from app import database
from app.core.channel_paths import projetos_dir
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.infrastructure import (
    antigravity_cli_client,
    asr_local,
    causa_da_falha,
    claude_cli_client,
)

# No topo, e não onde se usa: módulo importado depois de `Banco.abrir` guardaria para
# sempre o banco daquele teste.
from app.main import app
from app.models import Base, Corte, CorteSnapshot, Projeto
from app.services import cadeia_da_analise, ingestao, retomada_da_cadeia, tasks
from app.services.ingestao import IngestaoService
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Só acusa quem nunca termina: o runner Windows do CI já parou inteiro por 23 s.
ESPERA_SEG = 90.0
_FRASE = "a gente votou favorável e eu vou explicar por que isso importa agora"

# O corte A sai nas duas análises: a junção (RN-53) o alarga em vez de criar outro. Os dois
# começam no mesmo intervalo de 30 s, para a segunda análise reconhecê-lo (D-298).
CORTES = {
    "claude": [("CORTE-A", 60, 180), ("CORTE-B", 300, 400)],
    "gemini": [("CORTE-A2", 62, 190), ("CORTE-C", 500, 590)],
}


def falas() -> list[dict]:
    return [{"start": float(s), "end": s + 4.0, "texto": _FRASE} for s in range(0, 900, 4)]


class IasDeMentira:
    """Responde pelos dois CLIs e guarda, na ordem, o que cada um recebeu."""

    def __init__(self) -> None:
        self.chamadas: list[tuple[str, str]] = []
        self.mapas: list[str] = []  # RN-75: quem fez o mapa de assuntos, à parte
        self.quebradas: dict[str, str] = {}
        # (ia, etapa) que fica presa até `soltar`, para olhar a cadeia no meio.
        self.segurar: tuple[str, str] | None = None
        self.soltar = threading.Event()
        self.ao_mesmo_tempo = 0
        self.pico = 0

    def analises(self) -> list[str]:
        return [ia for ia, etapa in self.chamadas if etapa == "analise"]

    def trechos(self) -> list[tuple[str, str]]:
        return [(ia, etapa) for ia, etapa in self.chamadas if etapa != "analise"]

    def responder(self, ia: str, prompt: str) -> dict:
        if '"ultimo_bloco"' in prompt:
            self.mapas.append(ia)
            fim = int(re.findall(r"^\[(\d+)\] \(", prompt, re.MULTILINE)[-1])
            return {"assuntos": [{"bloco": 0, "titulo": "Assunto"}], "ultimo_bloco": fim}
        corte = next((c for todos in CORTES.values() for c in todos if f"{c[0]}\n" in prompt), None)
        etapa = corte[0] if corte else "analise"
        self.chamadas.append((ia, etapa))
        self.ao_mesmo_tempo += 1
        self.pico = max(self.pico, self.ao_mesmo_tempo)
        try:
            if self.segurar == (ia, etapa):
                self.soltar.wait(ESPERA_SEG)
            if ia in self.quebradas:
                raise causa_da_falha.ErroDoCli(self.quebradas[ia], causa=causa_da_falha.SEM_LOGIN)
        finally:
            self.ao_mesmo_tempo -= 1
        if corte is None:
            return {
                "cortes": [
                    {"titulo_proposto": t, "inicio_seg": i, "fim_seg": f} for t, i, f in CORTES[ia]
                ]
            }
        meio = (corte[1] + corte[2]) / 2
        return {"desvios": [{"inicio_seg": meio, "fim_seg": meio + 8, "descricao": "digressão"}]}

    def ligar(self, monkeypatch) -> None:
        def claude(prompt, **_opcoes):
            return {"result": json.dumps(self.responder("claude", prompt))}

        def agy(prompt, **_opcoes):
            return {"status": "SUCCESS", "response": json.dumps(self.responder("gemini", prompt))}

        monkeypatch.setattr(claude_cli_client, "_run_sync", claude)
        monkeypatch.setattr(antigravity_cli_client, "_run_sync", agy)


def ligar_o_youtube(monkeypatch, *, com_legenda: bool = True) -> None:
    async def baixar(projeto_id, *_a, **_kw):
        video = projetos_dir() / projeto_id / "video.mkv"
        video.parent.mkdir(parents=True, exist_ok=True)
        video.write_bytes(b"mkv")
        return str(video)

    async def extrair(*_a, **_kw):
        if not com_legenda:
            raise TranscricaoIndisponivelError("O YouTube não publicou legenda para esta live.")
        return falas()

    async def do_audio(_video, _ao_avancar):
        return falas()

    monkeypatch.setattr(IngestaoService, "_baixar_video", staticmethod(baixar))
    monkeypatch.setattr(IngestaoService, "_extrair_legenda", staticmethod(extrair))
    monkeypatch.setattr(ingestao, "agendar_medicao_da_sincronia", lambda *_a: None)
    monkeypatch.setattr(asr_local, "instalado", lambda: True)
    monkeypatch.setattr(asr_local, "transcrever_falas", do_audio)
    monkeypatch.setattr(cadeia_da_analise, "FOLGA_ENTRE_CORTES_SEG", 0)


class Banco:
    """Um SQLite em arquivo no lugar do banco do canal, em todo módulo que o usa."""

    def __init__(self, arquivo: Path, monkeypatch) -> None:
        self.arquivo = arquivo
        self._monkeypatch = monkeypatch
        self._engines: list = []

    async def abrir(self) -> None:
        engine = create_async_engine(f"sqlite+aiosqlite:///{self.arquivo.as_posix()}")
        self._engines.append(engine)
        async with engine.begin() as conexao:
            await conexao.run_sync(Base.metadata.create_all)
        fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        em_uso = database.AsyncSessionLocal
        for modulo in list(sys.modules.values()):
            if getattr(modulo, "AsyncSessionLocal", None) is em_uso:
                self._monkeypatch.setattr(modulo, "AsyncSessionLocal", fabrica)

    async def fechar(self) -> None:
        for engine in self._engines:
            await engine.dispose()

    async def gravar(self, *linhas) -> None:
        async with database.AsyncSessionLocal() as db, db.begin():
            db.add_all(linhas)

    async def projeto(self, projeto_id: str) -> Projeto:
        async with database.AsyncSessionLocal() as db:
            return await db.get(Projeto, projeto_id)

    async def cortes(self, projeto_id: str) -> dict[str, dict]:
        """titulo -> {ias, desvios, geracoes}, na ordem da live."""
        async with database.AsyncSessionLocal() as db:
            linhas = await db.execute(
                select(Corte, CorteSnapshot.origem_analise)
                .join(CorteSnapshot, CorteSnapshot.corte_id == Corte.id)
                .where(Corte.projeto_id == projeto_id)
                .order_by(Corte.numero)
            )
            return {
                corte.titulo_proposto: {
                    "ias": origem,
                    "desvios": json.loads(corte.desvios or "[]"),
                    "geracoes": corte.trechos_geracoes,
                }
                for corte, origem in linhas.all()
            }


def cliente() -> httpx.AsyncClient:
    transporte = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transporte, base_url="http://localhost:8000")


async def criar_live(http: httpx.AsyncClient, video: str = "pVpYFXQS5Gk") -> str:
    """O único gesto do operador: colar a URL."""
    resposta = await http.post(
        "/api/projetos", json={"youtube_url": f"https://www.youtube.com/watch?v={video}"}
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()["id"]


async def esperar_o_fundo() -> None:
    """Até nenhuma tarefa de fundo sobrar, sem tocar em rota nenhuma."""
    async with asyncio.timeout(ESPERA_SEG):
        while tasks._background_tasks:
            await asyncio.sleep(0.01)


async def esperar(condicao) -> None:
    async with asyncio.timeout(ESPERA_SEG):
        while not condicao():
            await asyncio.sleep(0.01)


async def subir_o_backend() -> list[str]:
    """O boot: a memória do processo começa vazia, e só o banco sobrevive."""
    cadeia_da_analise._em_curso.clear()
    return await retomada_da_cadeia.retomar_interrompidas()
