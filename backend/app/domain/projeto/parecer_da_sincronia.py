"""O que o app concluiu da sincronia de um bruto pronto (RN-56).

Todo bruto tem um parecer. O silêncio não dizia se estava tudo certo, se faltou medida ou se o
bruto era de antes da correção. `Base` é o que se sabe sem abrir o vídeo: o registro do bruto e
a medida da live. "No tempo" não está aqui: só a medição do próprio bruto sustenta isso.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.domain.compartilhado.atraso_da_webcam import SOBRA_MINIMA_MS
from app.domain.projeto.sincronia_da_live import (
    JANELAS_POR_BLOCO,
    falta_confirmar_o_atraso,
    ler_degraus,
    obter_atraso_no_instante,
    passa_do_vies,
)


class Base(StrEnum):
    A_MAO_PENDENTE = "a_mao_pendente"  # a sincronia à mão mudou depois deste bruto
    CORRIGIDO = "corrigido"
    A_MAO = "a_mao"
    MONTADO = "montado"
    ANTIGO = "antigo"  # sem registro do que foi corrigido
    SEM_A_CORRECAO = "sem_a_correcao"  # o próximo bruto corrige, e este saiu sem
    SEM_MEDIDA = "sem_medida"
    SEM_SINAL = "sem_sinal"
    NAO_MEXEU = "nao_mexeu"  # a live está fora, e o app não corrige
    SEM_ATRASO = "sem_atraso"


class Motivo(StrEnum):
    """Por que a medida da live não conseguiu comparar a boca com a voz."""

    LIVE_CURTA = "live_curta"
    POUCO_ROSTO = "pouco_rosto"
    SEM_PAR = "sem_par"  # havia rosto, e a boca não casou com a voz
    INSTAVEL = "instavel"  # o atraso apareceu, e não se sustentou


# Com rosto em menos de um quarto da live, o primeiro suspeito é o lugar do recorte. Não prova:
# a câmera pode ter ficado desligada. Por isso a tela pede para conferir, e não afirma.
_ROSTO_ESPERADO = 0.25


@dataclass(frozen=True)
class RegistroDoBruto:
    """Com que sincronia o bruto do disco saiu."""

    a_mao: bool
    a_mao_mudou_depois: bool
    # Quanto a webcam andou em cada pedaço; vazio quando o registro não guarda os ms.
    webcam_ms: list[int]
    webcam_corrigida: bool
    tem_registro: bool
    montado: bool
    # "Deixar como está" onde o bruto já não corrigia nada: a decisão vale sem refazê-lo.
    deixou_como_esta: bool = False


def concluir_a_base(
    registro: RegistroDoBruto, webcam: dict[str, Any] | None, *, medido_ms: int, corrige_ms: int
) -> Base:
    """O parecer que vale, do que o operador fez ao que a medida da live diz.

    `webcam` é a medida da camada; `medido_ms`, o atraso dela neste bruto; `corrige_ms`, o que
    o próximo bruto corrigiria sozinho.
    """
    if registro.a_mao_mudou_depois:
        return Base.A_MAO_PENDENTE
    if registro.webcam_corrigida:
        return Base.CORRIGIDO
    if registro.a_mao:
        return Base.A_MAO
    if registro.montado:
        return Base.MONTADO
    if not registro.tem_registro:
        return Base.ANTIGO
    if corrige_ms:
        return Base.SEM_A_CORRECAO
    if registro.deixou_como_esta:
        return Base.A_MAO
    return _concluir_da_medida(webcam, medido_ms)


def _concluir_da_medida(webcam: dict[str, Any] | None, medido_ms: int) -> Base:
    if webcam is None or falta_confirmar_o_atraso(webcam):
        return Base.SEM_MEDIDA
    if medido_ms:
        return Base.NAO_MEXEU
    # O nível passa do viés e o atraso da live não se sustentou: a medida não decide.
    duvidosa = passa_do_vies(webcam.get("atraso_normal_ms")) and not webcam["atraso_da_live_ms"]
    return Base.SEM_SINAL if duvidosa or not webcam["conclusiva"] else Base.SEM_ATRASO


def obter_o_maior_atraso(webcam: dict[str, Any] | None, trechos: list[tuple[float, float]]) -> int:
    """O maior atraso que a medida da live aponta nestes trechos, corrija o app ou não."""
    if webcam is None or not webcam["conclusiva"]:
        return 0
    degraus = ler_degraus(webcam["degraus"])
    inteira = int(webcam.get("atraso_da_live_ms") or 0)
    viradas = sorted({b for d in degraus for b in (d.inicio_seg, d.fim_seg)})
    totais = []
    for de, ate in trechos:
        # O atraso muda no meio do trecho: conta o de cada lado da virada.
        comecos = [de, *(v for v in viradas if de < v < ate)]
        totais += [inteira + obter_atraso_no_instante(degraus, comeco) for comeco in comecos]
    maior = max(totais, key=abs, default=0)
    return maior if abs(maior) >= SOBRA_MINIMA_MS else 0


def explicar_a_falta_de_sinal(webcam: dict[str, Any]) -> Motivo:
    """O que os números da medida sustentam sobre a live em que ela não decidiu."""
    if webcam["conclusiva"]:
        return Motivo.INSTAVEL
    medidas, com_rosto = webcam["janelas_medidas"], webcam["janelas_com_rosto"]
    if medidas < JANELAS_POR_BLOCO:
        return Motivo.LIVE_CURTA
    if com_rosto < JANELAS_POR_BLOCO or com_rosto < medidas * _ROSTO_ESPERADO:
        return Motivo.POUCO_ROSTO
    return Motivo.SEM_PAR
