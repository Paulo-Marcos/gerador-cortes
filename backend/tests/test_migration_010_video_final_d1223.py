"""D-1223: a migration 010 acerta os cortes que perderam o vídeo final antes da correção.

Nada desligava o `is_pos_producao`: corte limpo ou riscado ficava em 1 para sempre.
A migration zera o sinal só onde o `upload_ready/video.mp4` não existe. Ela roda
pelo caminho do boot (`aplicar_migrations`), a partir de um banco na versão 9.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from app.core import channel_paths
from app.migrations import aplicar_migrations
from app.models import Base, Corte
from sqlalchemy import insert, text
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.fixture
def raiz(monkeypatch, tmp_path) -> Path:
    # `_projetos_legado` lê o `PROJETOS_DIR`; sem canal ativo é a raiz dos dados.
    monkeypatch.setenv("PROJETOS_DIR", str(tmp_path))
    monkeypatch.setattr(channel_paths, "_instance_root", lambda: tmp_path / "instance")
    return tmp_path


def _video_final(raiz: Path, corte_id: str) -> None:
    video = raiz / "p1" / "cortes" / corte_id / "upload_ready" / "video.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"mp4")


async def _migrar_da_versao_9(cortes: dict[str, tuple[int, str]]) -> dict[str, tuple]:
    """Semeia `id -> (sinal, url publicada)`, migra e devolve o que ficou."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            for numero, (corte_id, (sinal, url)) in enumerate(cortes.items(), 1):
                await conn.execute(
                    insert(Corte.__table__).values(
                        id=corte_id,
                        projeto_id="p1",
                        numero=numero,
                        titulo_proposto=corte_id,
                        inicio_hms="00:00:00",
                        fim_hms="00:01:00",
                        inicio_seg=0.0,
                        fim_seg=60.0,
                        is_pos_producao=sinal,
                        youtube_url_publicado=url,
                    )
                )
            await conn.execute(text("PRAGMA user_version = 9"))
            await aplicar_migrations(conn)
            linhas = await conn.execute(
                text("SELECT id, is_pos_producao, youtube_url_publicado FROM cortes")
            )
            return {linha[0]: (linha[1], linha[2]) for linha in linhas.fetchall()}
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_zera_o_sinal_so_onde_o_video_final_nao_existe(raiz):
    _video_final(raiz, "com-video")

    depois = await _migrar_da_versao_9({"com-video": (1, ""), "sem-video": (1, "")})

    assert depois["sem-video"][0] == 0
    assert depois["com-video"][0] == 1


@pytest.mark.asyncio
async def test_nao_acende_sinal_e_nao_mexe_na_publicacao(raiz):
    """O publicado segue "Pronto" no mapa pela publicação, que a migration não toca.

    Acender não é com ela: o corte com arquivo e sinal 0 já sai 1 na leitura da API.
    """
    _video_final(raiz, "apagado-com-video")

    depois = await _migrar_da_versao_9(
        {"publicado": (1, "https://youtu.be/abc"), "apagado-com-video": (0, "")}
    )

    assert depois["publicado"] == (0, "https://youtu.be/abc")
    assert depois["apagado-com-video"][0] == 0
