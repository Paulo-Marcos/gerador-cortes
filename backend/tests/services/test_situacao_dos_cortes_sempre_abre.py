"""A rota da tela de publicar abre em qualquer situação de capítulos e de vídeo (RN-74, D-1341).

Ela lê poucas colunas do corte, e uma fora da lista derruba a resposta do projeto inteiro.
"""

import itertools
import json
from unittest.mock import AsyncMock

import pytest
from app.models import Corte, MetadadoCorte
from app.routers import export as export_router
from app.services import descricao_do_envio, validacao_publicacao
from app.services.render import origem_dos_artefatos
from sqlalchemy import select

from tests.services.test_capitulos_pontuais import _com_descricao, _texto, bancada, corte, ia
from tests.services.test_capitulos_seguem_o_video import _final_feito_de

__all__ = ["bancada", "corte", "ia"]

_INTEIRO = [(1000.0, 1100.0)]
_LISTAS = {
    "boa": ("00:00 Um", "00:30 Dois", "01:20 Três"),
    "torta": ("00:00 Um", "00:44 Dois", "07:10 Três"),
    "de dois": ("00:00 Um", "00:44 Dois"),
    "sem lista": (),
}


def _origem(bancada):  # noqa: F811
    return bancada.projetos / "p1/cortes/c1/upload_ready/video.mp4.origem.json"


def _video(bancada, situacao: str) -> None:  # noqa: F811
    _final_feito_de(bancada, _INTEIRO)
    if situacao == "sem registro":
        _origem(bancada).unlink()
    elif situacao == "troca interrompida":
        registro = json.loads(_origem(bancada).read_text())
        registro["identidade"] = origem_dos_artefatos._EM_TROCA
        _origem(bancada).write_text(json.dumps(registro))


async def _na_rota(bancada) -> list[str]:  # noqa: F811
    async with bancada.sessoes() as db:
        cortes = (await export_router.status_export("p1", db))["cortes"]
    return next(c for c in cortes if c["corte_id"] == "c1")["avisos_do_envio"]


async def _de_verdade(bancada) -> list[str]:  # noqa: F811
    """O mesmo aviso com o corte carregado inteiro."""
    async with bancada.sessoes() as db:
        meta = (await db.scalars(select(MetadadoCorte))).one()
        return await descricao_do_envio.avisos(meta, await db.get(Corte, "c1"))


@pytest.mark.asyncio
@pytest.mark.parametrize("video", ["com registro", "sem registro", "troca interrompida"])
@pytest.mark.parametrize("com_bruto", [True, False], ids=["com bruto", "sem bruto"])
async def test_a_situacao_abre_e_diz_o_mesmo_aviso(corte, monkeypatch, video, com_bruto):  # noqa: F811
    if com_bruto:
        await corte.gerar_bruto()
    await _com_descricao(corte, "")
    _video(corte, video)
    casos = itertools.product(
        _LISTAS.values(), ("", json.dumps({"trechos": _INTEIRO})), (100.0, 140.0, None), ("", "V")
    )
    for linhas, na_live, medida, publicado in casos:
        medir = AsyncMock(return_value=medida)
        monkeypatch.setattr(validacao_publicacao, "medir_o_final", medir)
        async with corte.sessoes() as db:
            meta = (await db.scalars(select(MetadadoCorte))).one()
            meta.descricao_youtube, meta.capitulos_na_live = _texto(*linhas), na_live
            o_corte = await db.get(Corte, "c1")
            o_corte.status, o_corte.youtube_video_id = "processado", publicado
            await db.commit()
        assert await _na_rota(corte) == await _de_verdade(corte), (linhas, na_live, medida)
        # Sem capítulo, a duração não decide nada: não vale abrir o arquivo.
        assert medir.await_count == (2 if linhas else 0)
