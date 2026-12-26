"""O que é da live levado para um trecho dela: a legenda e a medida da webcam (RN-69)."""

from __future__ import annotations

from typing import Any

from app.domain.projeto.fala_do_intervalo import palavras_com_tempo
from app.domain.projeto.sincronia_da_live import (
    converter_degraus_em_json,
    ler_atraso_da_live_inteira,
    ler_degraus,
)
from app.domain.projeto.transcricao_utils import limpar_e_ordenar_transcricao


def recortar_transcricao(
    transcricao: list[dict], inicio_seg: float, fim_seg: float, *, comeca_em: float
) -> list[dict]:
    """As falas de `[inicio_seg, fim_seg)`, com o tempo contado a partir de `comeca_em`.

    Vale o instante de cada palavra: a linha que cruza a borda entra só com as de dentro.
    O falante não vem: SPEAKER_00 é uma pessoa em cada live.
    """
    desloca = comeca_em - inicio_seg
    recortada = []
    for linha in limpar_e_ordenar_transcricao(transcricao):
        if linha["end"] <= inicio_seg or linha["start"] >= fim_seg:
            continue
        palavras = palavras_com_tempo(linha)
        dentro = [i for i, (_, t) in enumerate(palavras) if inicio_seg <= t < fim_seg]
        if not dentro:
            continue
        comeco = palavras[dentro[0]][1]
        nova = {
            "start": round(comeco + desloca, 3),
            "end": round(max(comeco + 0.05, min(linha["end"], fim_seg)) + desloca, 3),
            "texto": " ".join(palavras[i][0] for i in dentro),
        }
        if linha.get("palavras"):
            nova["palavras"] = [_deslocar(linha["palavras"][i], desloca) for i in dentro]
        recortada.append(nova)
    return recortada


def _deslocar(palavra: dict, desloca: float) -> dict:
    tempos = {
        campo: round(float(palavra[campo]) + desloca, 3)
        for campo in ("inicio_seg", "fim_seg")
        if palavra.get(campo) is not None
    }
    return {**palavra, **tempos}


def recortar_medida(
    medida: dict[str, Any] | None, inicio_seg: float, fim_seg: float
) -> dict[str, Any] | None:
    """O atraso da webcam dentro do trecho e o retângulo dela, em pixels da live (RN-56).

    `None` é "não se sabe"; sem degraus é "medida, e não há o que corrigir". `sem_sinal`
    marca a que foi medida e não respondeu: não se mede de novo, mas também não se sabe.
    `atraso_da_live_ms` só existe quando a webcam atrasou a live inteira: não se corrige, avisa-se.
    """
    try:
        webcam = medida["camadas"]["webcam"]  # type: ignore[index]
        caixa, conclusiva = list(webcam["caixa"]), webcam["conclusiva"]
    except (KeyError, TypeError):
        return None
    degraus = [
        {
            **degrau,
            "inicio_seg": max(degrau["inicio_seg"], inicio_seg),
            "fim_seg": min(degrau["fim_seg"], fim_seg),
        }
        for degrau in converter_degraus_em_json(ler_degraus(webcam["degraus"]))
        if degrau["inicio_seg"] < fim_seg and degrau["fim_seg"] > inicio_seg
    ]
    if not conclusiva:
        return {"caixa": caixa, "degraus": [], "sem_sinal": True}
    recorte = {"caixa": caixa, "degraus": degraus}
    atraso_ms = ler_atraso_da_live_inteira(webcam)
    return {**recorte, "atraso_da_live_ms": atraso_ms} if atraso_ms else recorte


def sabe_o_atraso(medida: dict[str, Any] | None) -> bool:
    """Se dá para confiar na boca do trecho, corrigida ou já em sincronia (RN-56)."""
    return medida is not None and not medida.get("sem_sinal")
