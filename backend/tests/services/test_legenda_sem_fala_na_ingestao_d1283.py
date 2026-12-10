"""D-1283: a ingestão e o "Refazer transcrição" recusam a legenda só de ruído.

Antes a legenda degenerada do YouTube era gravada como boa e todo o resto (propor
cortes, trechos, metadados) seguia lendo nada. Agora `_extrair_legenda` a trata
como legenda indisponível: o projeto fica em `erro` com o motivo na tela e o
"Refazer transcrição" responde 400 sem sobrescrever a transcrição gravada (D-444).
"""

import asyncio
import json

import pytest
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.services import ingestao as ingestao_module
from app.services.ingestao import IngestaoService

_URL = "https://youtu.be/abc12345678"


class _ProcessoFake:
    returncode = 0

    async def communicate(self):
        return b"", b""


def _json3_so_ruido() -> str:
    """Palavras soltas ao longo de 76 minutos, como a live pVpYFXQS5Gk."""
    ruido = ["Língua estrangeira.", "Fore!", "estrangeiro.", "[música]"]
    eventos = [
        {"tStartMs": i * 21_000, "dDurationMs": 2000, "segs": [{"utf8": ruido[i % 4]}]}
        for i in range(215)
    ]
    return json.dumps({"events": eventos})


@pytest.fixture
def pasta_de_legendas(monkeypatch, tmp_path):
    subs = tmp_path / "proj-1" / "subtitles"
    subs.mkdir(parents=True)

    async def _sem_saida(*_args, **_kwargs):
        return _ProcessoFake()

    monkeypatch.setattr(ingestao_module, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", _sem_saida)
    return subs


@pytest.mark.asyncio
async def test_json3_so_de_ruido_vira_legenda_indisponivel(pasta_de_legendas):
    (pasta_de_legendas / "sub.pt.json3").write_text(_json3_so_ruido(), encoding="utf-8")

    with pytest.raises(TranscricaoIndisponivelError, match="sem fala"):
        await IngestaoService._extrair_legenda("proj-1", _URL)


@pytest.mark.asyncio
async def test_vtt_vazio_nao_vira_transcricao_vazia(pasta_de_legendas):
    # O `sub.pt.vtt` da live degenerada tinha 0 bytes: virava `[]` gravado sem aviso.
    (pasta_de_legendas / "sub.pt.vtt").write_text("", encoding="utf-8")

    with pytest.raises(TranscricaoIndisponivelError, match="sem fala"):
        await IngestaoService._extrair_legenda("proj-1", _URL)
