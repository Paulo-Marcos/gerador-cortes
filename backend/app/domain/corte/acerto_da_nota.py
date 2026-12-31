"""RN-92: a IA acertou neste motivo da nota do bruto?

A marca do operador vale sempre. Sem ela, o que ele fez no corte responde, para o motivo de
gravidade `media` ou `grave`: mexeu naquele ponto, a IA acertou; aprovou o corte sem mexer, a
sugestão não era tudo isso. A dedução só vale na nota cujos motivos ele abriu, e no corte aprovado:
não mexer no que não se leu, ou no que ainda se edita, não diz nada sobre a IA.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Literal

from app.domain.compartilhado.tempo_da_live import (
    Trecho,
    instante_na_live,
    instante_no_bruto,
    mesmos_trechos,
    tocado,
)
from app.domain.corte.motivos_na_live import segundos_do_momento
from app.domain.corte.motivos_no_bruto import e_deste_bruto

Julgamento = Literal["acertou", "nao_acertou"]
QuemJulgou = Literal["operador", "app"]

# `leve` fica fora: deixar passar um defeito pequeno não quer dizer que ele não existe.
_DEDUZ_NAS_GRAVIDADES = frozenset({"media", "grave"})
# Quanto se ouve antes e depois do ponto. O avaliador dá o tempo em segundos inteiros, e a
# correção costuma ser na frase vizinha.
VIZINHANCA_SEG = 5.0
# Abaixo disto a porcentagem engana: um caso a mais muda o número em mais de dez pontos.
MINIMO_PARA_PORCENTAGEM = 10


def julgar(
    apontamentos: list[dict],
    marcas: Mapping[str, Julgamento],
    da_nota: Sequence[Trecho],
    de_agora: Sequence[Trecho],
    *,
    pode_deduzir: bool,
) -> list[dict]:
    """Os apontamentos com `julgamento` e `julgado_por`; os dois `None` = sem resposta.

    `marcas` é a do operador, pela posição do motivo na nota. `pode_deduzir`: ele abriu os
    motivos desta nota e o corte está aprovado.
    """
    return [
        {**a, **_julgamento(a, marcas.get(str(i)), da_nota, de_agora, pode_deduzir)}
        for i, a in enumerate(apontamentos)
    ]


def mexeu_no_ponto(
    momento: object, da_nota: Sequence[Trecho], de_agora: Sequence[Trecho]
) -> bool | None:
    """O que toca em volta do ponto mudou desde a nota? `None` = não se sabe onde ele fica.

    Exemplo:
        >>> da_nota = [(100.0, 130.0), (150.0, 200.0)]
        >>> mexeu_no_ponto("00:30", da_nota, [(100.0, 128.0), (150.0, 200.0)])
        True
        >>> mexeu_no_ponto("00:30", da_nota, [(110.0, 130.0), (150.0, 200.0)])
        False
    """
    seg = segundos_do_momento(momento)
    if seg is None or not da_nota or not e_deste_bruto(seg, da_nota):
        return None
    # O tempo vem arredondado e pode passar do fim: sem isto, as duas janelas não se alinham.
    seg = min(seg, sum(acaba - comeca for comeca, acaba in da_nota))
    na_live = instante_na_live(seg, da_nota)
    agora = instante_no_bruto(na_live, de_agora) if na_live is not None else None
    if agora is None:
        return True
    return not mesmos_trechos(_em_volta(seg, da_nota), _em_volta(agora, de_agora))


def indice_de_acerto(motivos: Iterable[tuple[str, dict]]) -> list[dict]:
    """O acerto por IA e, dentro dela, por tipo de motivo; `motivos` são `(ia, apontamento)`.

    Só entra o motivo com resposta. Os tipos vêm do que tem mais casos para o que tem menos.
    """
    por_ia: dict[str, dict[str, list[dict]]] = {}
    for ia, motivo in motivos:
        if motivo["julgamento"]:
            por_ia.setdefault(ia, {}).setdefault(motivo["tipo"], []).append(motivo)
    return [
        {
            "ia": ia,
            **_contagem([m for deste in tipos.values() for m in deste]),
            "tipos": [
                {"tipo": tipo, **_contagem(deste)}
                for tipo, deste in sorted(tipos.items(), key=lambda t: (-len(t[1]), t[0]))
            ],
        }
        for ia, tipos in sorted(por_ia.items())
    ]


def _julgamento(
    apontamento: dict,
    marca: Julgamento | None,
    da_nota: Sequence[Trecho],
    de_agora: Sequence[Trecho],
    pode_deduzir: bool,
) -> dict:
    if marca:
        return _resposta(marca, "operador")
    if not pode_deduzir or apontamento.get("gravidade") not in _DEDUZ_NAS_GRAVIDADES:
        return _resposta(None, None)
    mexeu = mexeu_no_ponto(apontamento.get("momento"), da_nota, de_agora)
    if mexeu is None:
        return _resposta(None, None)
    return _resposta("acertou" if mexeu else "nao_acertou", "app")


def _resposta(julgamento: Julgamento | None, por: QuemJulgou | None) -> dict:
    return {"julgamento": julgamento, "julgado_por": por}


def _em_volta(seg: float, trechos: Sequence[Trecho]) -> list[Trecho]:
    return tocado(seg - VIZINHANCA_SEG, seg + VIZINHANCA_SEG, trechos)


def _contagem(motivos: list[dict]) -> dict:
    casos = len(motivos)
    acertos = sum(m["julgamento"] == "acertou" for m in motivos)
    return {
        "casos": casos,
        "acertos": acertos,
        "marcados": sum(m["julgado_por"] == "operador" for m in motivos),
        "porcentagem": round(100 * acertos / casos) if casos >= MINIMO_PARA_PORCENTAGEM else None,
    }
