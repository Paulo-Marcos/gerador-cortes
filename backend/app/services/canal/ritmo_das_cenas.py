"""O ritmo de leitura das cenas do canal ativo (D-1338, RN-56).

Decide quanto tempo o texto fica em tela e quantas palavras a IA pode escrever por cena.
Vive no `settings.db`, por canal, editável na tela de Canais (ADR-0012): cada canal tem o
seu nível de retenção. Vale na próxima geração; o plano já gravado não muda.
"""

from __future__ import annotations

from pathlib import Path

from app.core import channel_paths
from app.domain.corte.tempo_de_leitura import (
    RITMO_PADRAO,
    RitmoDeLeitura,
    contrato_do_tamanho,
    ritmo_valido,
)
from app.infrastructure import ritmo_das_cenas_store


def _banco_e_canal() -> tuple[Path, str]:
    return channel_paths.settings_db_path(), channel_paths.active_channel_root().name


def ritmo_do_canal() -> RitmoDeLeitura:
    """O ritmo que vale para o canal; o nunca configurado usa o padrão."""
    gravado = ritmo_das_cenas_store.ler(*_banco_e_canal())
    return RitmoDeLeitura(**gravado) if gravado else RITMO_PADRAO


def gravar_ritmo(palavras_por_minuto: int, tempo_maximo_seg: int) -> RitmoDeLeitura:
    ritmo = ritmo_valido(palavras_por_minuto, tempo_maximo_seg)
    ritmo_das_cenas_store.gravar(
        *_banco_e_canal(),
        palavras_por_minuto=ritmo.palavras_por_minuto,
        tempo_maximo_seg=ritmo.tempo_maximo_seg,
    )
    return ritmo


def contrato() -> str:
    """O pedido de tamanho de texto que entra no prompt de cenas deste canal."""
    return contrato_do_tamanho(ritmo_do_canal())
