"""Mixin do `ExportService` que escreve os metadados ao lado do vídeo pronto (E-006)."""

import json
from pathlib import Path

from app.database import AsyncSessionLocal


class _ExportProcessamentoMixin:
    @staticmethod
    async def _gerar_metadados_txt(corte_id: str, upload_dir: Path):
        """Gera arquivo de texto com metadados prontos para copiar no YouTube Studio."""
        from app.models import MetadadoCorte
        from sqlalchemy import select

        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(MetadadoCorte).where(MetadadoCorte.corte_id == corte_id)
            )
            meta = result.scalar_one_or_none()

        if not meta:
            return

        tags = json.loads(meta.tags_youtube or "[]")
        conteudo = f"""=== TÍTULO ===
{meta.titulo_youtube}

=== DESCRIÇÃO ===
{meta.descricao_youtube}

=== TAGS ===
{", ".join(tags)}
"""
        (upload_dir / "metadados.txt").write_text(conteudo, encoding="utf-8")
