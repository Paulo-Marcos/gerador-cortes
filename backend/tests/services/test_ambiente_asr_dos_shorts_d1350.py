"""D-1350: a transcrição dos shorts aparece nos Pré-requisitos.

Na PROD ela ficou desligada meses, com o cartão dizendo "Tudo instalado.": a legenda
queimada saía da automática do YouTube e nada avisava.
"""

from dataclasses import replace
from pathlib import Path

import pytest
from app.infrastructure.render.video_encoder import VideoEncoder
from app.services import ambiente


def _item(**sondas) -> ambiente.Checagem:
    """O item do ASR numa máquina com todo o resto no lugar."""
    maquina = ambiente.Sondas(
        achar_binario=lambda nome: f"C:/bin/{nome}.exe",
        existe=lambda _caminho: True,
        encoder=lambda: VideoEncoder.QSV,
        claude_cli=lambda: "C:/bin/claude.exe",
        agy_cli=lambda: "C:/bin/agy.exe",
        chrome=lambda: Path("C:/chrome.exe"),
        client_secrets=lambda: Path("C:/App/backend/client_secrets.json"),
        tem_chave_gemini=lambda: True,
    )
    checagens = ambiente.checar(replace(maquina, **sondas))
    return next(c for c in checagens if c.id == "asr_shorts")


def test_desligada_avisa_o_que_se_perde_e_qual_chave_ligar():
    item = _item(asr_ligado=lambda: False, asr_instalado=lambda: True)

    assert item.estado == "aviso", "é opcional: não pode dizer que o app não funciona"
    assert "desligada" in item.detalhe
    assert "legenda automática do YouTube" in item.como_resolver
    assert "sincronia" in item.como_resolver
    assert "ASR_LOCAL_HABILITADO=true" in item.como_resolver


def test_ligada_sem_o_faster_whisper_manda_instalar_e_nao_ligar():
    item = _item(asr_ligado=lambda: True, asr_instalado=lambda: False)

    assert item.estado == "aviso"
    assert "faster-whisper" in item.detalhe
    assert "bootstrap.ps1" in item.como_resolver
    assert "ASR_LOCAL_HABILITADO" not in item.como_resolver


def test_desligada_e_sem_o_faster_whisper_pede_as_duas_coisas():
    """Dizer só uma faria o operador reiniciar o app para descobrir a outra."""
    item = _item(asr_ligado=lambda: False, asr_instalado=lambda: False)

    assert item.estado == "aviso"
    instalar = item.como_resolver.index("bootstrap.ps1")
    ligar = item.como_resolver.index("ASR_LOCAL_HABILITADO=true")
    assert instalar < ligar, "o reinício vem por último, e uma vez só"


def test_ligada_e_instalada_fica_ok():
    assert _item(asr_ligado=lambda: True, asr_instalado=lambda: True).estado == "ok"


@pytest.mark.parametrize("ligado", [True, False])
def test_a_sonda_da_maquina_le_a_chave_de_verdade(monkeypatch, ligado):
    monkeypatch.setattr(ambiente.settings, "asr_local_habilitado", ligado)
    # Valores opostos: com iguais, uma sonda lendo a fonte da outra passaria.
    monkeypatch.setattr(ambiente.asr_local, "instalado", lambda: not ligado)

    sondas = ambiente.sondas_da_maquina()

    assert sondas.asr_ligado() is ligado
    assert sondas.asr_instalado() is not ligado
