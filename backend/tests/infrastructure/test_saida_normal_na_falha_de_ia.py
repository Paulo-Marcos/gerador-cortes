"""O aviso que o CLI de IA dá só na saída normal também fica gravado, sem e-mail de conta.

É onde o limite do Gemini pode aparecer: sem o texto, não há como ensinar o app a
reconhecê-lo (RN-90).
"""

from __future__ import annotations

import asyncio
import sys

import pytest
from app.config import settings
from app.core import channel_paths
from app.infrastructure import antigravity_cli_client as agy
from app.infrastructure import causa_da_falha
from app.infrastructure import claude_cli_client as cli
from app.routers import claude_ia as rota

# Inventado, e montado aqui para o detector de segredos do CI não o tomar por um de verdade.
_SEGREDO = "abc1" * 5


def _falha_gravada(modulo, script: str, tmp_path, monkeypatch) -> str:
    monkeypatch.setattr(channel_paths, "instance_root", lambda: tmp_path)
    monkeypatch.setattr(settings, "claude_cli_enabled", True)
    monkeypatch.setattr(settings, "claude_cli_retries", 0)
    monkeypatch.setattr(settings, "agy_cli_retries", 0)
    argv = [sys.executable, "-c", f"import sys\nsys.stdin.readline()\n{script}\nsys.exit(3)\n"]
    monkeypatch.setattr(modulo, "_montar_argv", lambda *_a: argv)

    with pytest.raises(causa_da_falha.ErroDoCli):
        asyncio.run(modulo.generate_text("p\n", model="m"))

    (chamada,) = asyncio.run(rota.listar_llm_calls()).chamadas
    return chamada.erro_stderr or ""


@pytest.mark.parametrize("modulo", [cli, agy])
def test_o_aviso_que_so_veio_na_saida_normal_fica_gravado_e_filtrado(modulo, tmp_path, monkeypatch):
    aviso = f"Cota de fulano@exemplo.com acabou; token={_SEGREDO}"
    script = f"print('x' * 5000)\nprint('{aviso}')"

    gravado = _falha_gravada(modulo, script, tmp_path, monkeypatch)

    assert gravado.endswith("Cota de [oculto] acabou; token=[oculto]")
    assert len(gravado) <= 2000


@pytest.mark.parametrize("modulo", [cli, agy])
def test_com_as_duas_saidas_nenhuma_empurra_a_outra_para_fora(modulo, tmp_path, monkeypatch):
    script = (
        "print('x' * 5000 + ' aviso normal')\nprint('y' * 5000 + ' aviso de erro', file=sys.stderr)"
    )

    gravado = _falha_gravada(modulo, script, tmp_path, monkeypatch)

    assert " aviso de erro\n[saída normal]\n" in gravado
    assert gravado.endswith(" aviso normal")
    assert len(gravado) <= 2000


@pytest.mark.parametrize(
    ("texto", "limpo"),
    [
        ("Conta fulano.de+tal@exemplo.com.br sem cota", "Conta [oculto] sem cota"),
        ("login?hint", "login?hint"),
        # A palavra inteira de uma vez: sobrar o começo é sinal de busca recomeçada letra a letra.
        ("a" * 100 + "@exemplo.com", "[oculto]"),
        ("https://x.com/?conta=fulano@exemplo.com", "https://x.com/?[oculto]"),
        ("<fulano@exemplo.com>,beltrano@exemplo.com", "<[oculto]>,[oculto]"),
        ("conta fulano%40exemplo.com", "conta [oculto]"),
        ("pacote claude-code@2.1.330 instalado", "pacote claude-code@2.1.330 instalado"),
    ],
)
def test_o_email_de_conta_e_mascarado_e_a_versao_do_pacote_nao(texto, limpo):
    assert causa_da_falha.sem_segredos(texto) == limpo
