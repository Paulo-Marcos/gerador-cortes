"""D-1286: o 429 do YouTube não é "ainda não publicou".

Quando o YouTube recusa o download da legenda com HTTP 429, o yt-dlp não escreve
arquivo nenhum, e a ingestão dizia que a legenda ainda não tinha saído: o operador
esperava horas por algo que já existia.
"""

import asyncio

import pytest
from app.domain.projeto.legenda_ausente import LegendaBloqueadaError
from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.services import ingestao as ingestao_module
from app.services.ingestao import IngestaoService

_URL = "https://youtu.be/pVpYFXQS5Gk"
_SAIDA_DO_429 = (
    b"[youtube] pVpYFXQS5Gk: Downloading subtitles: en-orig\n"
    b"WARNING: Unable to download video subtitles for 'en-orig': "
    b"HTTP Error 429: Too Many Requests\n"
)


class _ProcessoFake:
    returncode = 0
    pid = 0

    def __init__(self, saida: bytes):
        self._saida = saida

    async def communicate(self):
        return self._saida, None


def _yt_dlp_que_escreve(monkeypatch, tmp_path, saida: bytes) -> None:
    (tmp_path / "proj-1" / "subtitles").mkdir(parents=True)

    async def rodar(*_argv, **_kwargs):
        return _ProcessoFake(saida)

    monkeypatch.setattr(ingestao_module, "projetos_dir", lambda: tmp_path)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", rodar)


@pytest.mark.asyncio
async def test_429_sem_arquivo_diz_que_o_youtube_bloqueou(monkeypatch, tmp_path):
    _yt_dlp_que_escreve(monkeypatch, tmp_path, _SAIDA_DO_429)

    with pytest.raises(LegendaBloqueadaError) as erro:
        await IngestaoService._extrair_legenda("proj-1", _URL)

    mensagem = str(erro.value)
    assert "bloqueou" in mensagem
    assert "429" in mensagem
    assert "ainda não publicou" not in mensagem


@pytest.mark.asyncio
async def test_a_legenda_bloqueada_ainda_e_legenda_indisponivel(monkeypatch, tmp_path):
    """Quem já trata a falta de legenda (o 400 do Refazer, o erro da ingestão) trata esta."""
    _yt_dlp_que_escreve(monkeypatch, tmp_path, _SAIDA_DO_429)

    with pytest.raises(TranscricaoIndisponivelError):
        await IngestaoService._extrair_legenda("proj-1", _URL)


@pytest.mark.asyncio
async def test_controle_sem_429_segue_dizendo_que_ainda_nao_publicou(monkeypatch, tmp_path):
    _yt_dlp_que_escreve(monkeypatch, tmp_path, b"[info] There are no subtitles\n")

    with pytest.raises(TranscricaoIndisponivelError) as erro:
        await IngestaoService._extrair_legenda("proj-1", _URL)

    assert not isinstance(erro.value, LegendaBloqueadaError)
    assert "ainda não publicou" in str(erro.value)
