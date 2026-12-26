"""As regiões de layout na troca do bruto, no salvar da Pós e na junção (RN-72).

A regra mora em `domain/corte/ancora_da_regiao`. Aqui se guarda, em `Corte.layout_na_live`,
de que trechos saiu o bruto em que as regiões estão, a âncora de cada uma na live, o
estado do bruto anterior e o aviso da última troca. `layout_youtube.regioes` segue no
tempo do bruto: a prévia e o render leem como sempre.

Fora do `corte.py` e do `export.py`, que estão no teto da catraca de tamanho (D-771).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from app.core.channel_paths import para_relativo_ao_projeto, resolver_do_projeto
from app.domain.compartilhado.tempo_da_live import Trecho
from app.domain.corte import arranjo_blocos
from app.domain.corte.ancora_da_regiao import (
    RegiaoAncorada,
    RegioesLevadas,
    ancorar,
    levar_ao_novo_bruto,
)
from app.domain.corte.juncao_cortes import CAMPOS_TEMPO_REGIAO, deslocar_tempos
from app.domain.corte.segment_calculator import normalizar_desvio
from app.domain.corte.youtube_layout import mesclar_no_layout_do_corte, normalizar_layout_youtube
from app.infrastructure import trechos_do_bruto
from app.models import Corte
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

# A tela manda junto das regiões o bruto em que elas foram desenhadas. Não se grava.
BRUTO_DAS_REGIOES = "bruto_das_regioes"
_COLUNAS = ["layout_youtube", "layout_na_live", "arquivo_clip_path"]


@dataclass
class LayoutNaLive:
    """O que a coluna `layout_na_live` guarda. `trechos` vazio = ainda não se sabe."""

    bruto: str = ""
    trechos: list[Trecho] = field(default_factory=list)
    regioes: list[RegiaoAncorada] = field(default_factory=list)
    anterior: dict[str, Any] | None = None
    aviso: dict[str, Any] | None = None
    # A junção supôs os trechos, por falta de registro; o próximo bruto traz os de verdade.
    suposto: bool = False
    # Idem, no começo do corte juntado: é ele que a tela de antes da junção ainda mostra.
    comeco_suposto: bool = False


@dataclass(frozen=True)
class RegioesJuntas:
    """O que o corte que fica recebe na junção: as regiões e a coluna da âncora."""

    regioes: list[dict[str, Any]]
    layout_na_live: str
    # Onde o material do segundo começa no bruto juntado: os shorts dele andam isto (RN-73).
    comeca_o_segundo: float
    # De que trechos saiu o bruto de cada um, pelo id do corte; vazio = não se sabe.
    conhecidos: dict[str, list[Trecho]]


async def levar_as_regioes(
    db: AsyncSession, corte: Corte, bruto: Path, segmentos: Sequence[Trecho]
) -> None:
    """Põe as regiões do corte no tempo do bruto que acabou de sair.

    Chamada só com o bruto conferido e na transação que o grava: o que falha no meio não
    mexe em região nenhuma. A edição salva durante a geração, minutos depois de o corte ter
    sido lido, está no tempo do bruto antigo e entra na conta: relê o layout com a escrita
    presa, para nada ser gravado entre a leitura e o commit.
    """
    await prender_e_reler(db, corte)
    regioes = _regioes(corte)
    estado = _ler(getattr(corte, "layout_na_live", None))
    antigos = estado.trechos or _trechos_do_registro(corte)
    novos = [(round(i, 3), round(f, 3)) for i, f in segmentos]
    aviso = None
    if antigos:
        levadas = levar_ao_novo_bruto(regioes, estado.regioes, antigos, novos)
        if levadas.regioes != regioes:
            _gravar_regioes(corte, levadas.regioes)
        # A região de origem desconhecida segue assim até o operador salvar as regiões.
        aviso = _aviso(levadas, sem_registro=_em_duvida(estado))
        ancoradas = levadas.ancoradas
    else:
        # Bruto de antes do registro dos trechos: não há como saber de onde a região veio.
        ancoradas = ancorar(regioes, [], novos)
        aviso = {"sumiram": 0, "encolheram": 0, "sem_registro": True} if regioes else None
    corte.layout_na_live = _para_json(
        LayoutNaLive(
            bruto=para_relativo_ao_projeto(str(bruto), corte.projeto_id),
            trechos=novos,
            regioes=ancoradas,
            anterior={
                "bruto": str(corte.arquivo_clip_path or ""),
                "trechos": antigos,
                "regioes": [asdict(r) for r in estado.regioes],
            },
            aviso=aviso,
        )
    )


async def levar_o_que_a_tela_mandou(db: AsyncSession, corte: Corte, payload: dict) -> dict:
    """As mudanças do layout prontas para gravar, com as regiões no tempo do bruto de agora.

    As desenhadas sobre o bruto anterior, por uma tela que ainda não viu a troca, são
    levadas para o de agora. As outras chaves passam como vieram (RN-10).
    """
    mudancas = {k: v for k, v in payload.items() if k != BRUTO_DAS_REGIOES}
    if mudancas.get("regioes") is None:
        return mudancas
    await prender_e_reler(db, corte)
    estado = _ler(corte.layout_na_live)
    if not estado.trechos:
        return mudancas
    anterior = _ler(json.dumps(estado.anterior))
    desenhadas_em = payload.get(BRUTO_DAS_REGIOES)
    # Só confere quem vê o bruto de agora: a tela atrasada não vê, e depois de juntar
    # cortes ele ainda nem existe.
    atrasada = bool(desenhadas_em) and desenhadas_em not in (estado.bruto, corte.arquivo_clip_path)
    segue_em_duvida = estado.comeco_suposto or (_em_duvida(estado) and (atrasada or estado.suposto))
    # Quem mexe nas regiões já viu o que a troca fez com elas.
    estado.aviso = None
    do_anterior = desenhadas_em == anterior.bruto and desenhadas_em != estado.bruto
    if desenhadas_em and do_anterior and anterior.trechos:
        recebidas = normalizar_layout_youtube({"regioes": mudancas["regioes"]})["regioes"]
        levadas = levar_ao_novo_bruto(recebidas, anterior.regioes, anterior.trechos, estado.trechos)
        mudancas["regioes"], estado.regioes = levadas.regioes, levadas.ancoradas
        estado.aviso = _aviso(levadas)
    elif mudancas["regioes"] and (segue_em_duvida or (desenhadas_em and do_anterior)):
        # Do bruto sem registro não há conta: a dúvida fica.
        estado.aviso = _aviso(RegioesLevadas([]), sem_registro=True)
    corte.layout_na_live = _para_json(estado)
    return mudancas


def juntar_as_regioes(primeiro: Corte, segundo: Corte) -> RegioesJuntas:
    """As regiões dos dois cortes, as do segundo depois da duração do bruto do primeiro.

    É a do bruto em que as regiões estão, e não a calculada dos trechos de hoje: com trecho
    mexido depois do bruto, a calculada errava o lugar. A âncora dos dois segue junto, para
    o primeiro bruto do corte juntado pôr cada região no conteúdo dela.
    """
    trechos: list[Trecho] = []
    regioes: list[dict[str, Any]] = []
    ancoradas: list[RegiaoAncorada] = []
    conhecidos: dict[str, list[Trecho]] = {}
    desloca, em_duvida = 0.0, False
    for corte in (primeiro, segundo):
        dele = _regioes(corte)
        estado = _ler(corte.layout_na_live)
        em_duvida = em_duvida or _em_duvida(estado)
        conhecidos[corte.id] = estado.trechos or _trechos_do_registro(corte)
        # Os de hoje podem não ser os do bruto: há remoção que ainda não virou bruto.
        do_bruto = conhecidos[corte.id] or trechos_de_hoje(corte)
        desloca = sum(fim - ini for ini, fim in trechos)
        if corte.arquivo_clip_path and dele and not conhecidos[corte.id]:
            em_duvida = True
        regioes += deslocar_tempos(dele, desloca, CAMPOS_TEMPO_REGIAO)
        for presa in ancorar(dele, estado.regioes, do_bruto):
            visiveis = [(round(i + desloca, 3), round(f + desloca, 3)) for i, f in presa.visiveis]
            ancoradas.append(RegiaoAncorada(presa.config, presa.live, visiveis))
        trechos += do_bruto
    aviso = _aviso(RegioesLevadas(regioes, ancoradas, 0, 0), sem_registro=em_duvida)
    suposto = any(
        _ler(c.layout_na_live).suposto or not conhecidos[c.id] for c in (primeiro, segundo)
    )
    # Sem bruto nenhum não há suposição a conferir: nada foi marcado em cima dele.
    comeco = _ler(primeiro.layout_na_live).comeco_suposto or (
        bool(primeiro.arquivo_clip_path) and not conhecidos[primeiro.id]
    )
    na_live = _para_json(
        LayoutNaLive(
            trechos=trechos, regioes=ancoradas, aviso=aviso, suposto=suposto, comeco_suposto=comeco
        )
    )
    return RegioesJuntas(regioes, na_live, comeca_o_segundo=desloca, conhecidos=conhecidos)


@dataclass(frozen=True)
class TrocaDoBruto:
    """O bruto de agora e o anterior: de que arquivo e de que trechos da live saíram."""

    anterior: str
    antigos: list[Trecho]
    bruto: str
    novos: list[Trecho]
    # `novos` é suposição da junção: o bruto juntado ainda não foi gerado.
    suposto: bool = False
    # Idem, no começo: é nele que o short novo é marcado.
    comeca_suposto: bool = False


def ultima_troca(corte: Corte) -> TrocaDoBruto:
    """A última troca do bruto deste corte; trechos vazios = não se sabe."""
    estado = _ler(corte.layout_na_live)
    antes = _ler(json.dumps(estado.anterior))
    return TrocaDoBruto(
        anterior=antes.bruto,
        antigos=antes.trechos,
        bruto=estado.bruto,
        novos=trechos_de_agora(corte),
        suposto=estado.suposto,
        comeca_suposto=estado.comeco_suposto,
    )


def trechos_de_agora(corte: Corte) -> list[Trecho]:
    """De que trechos da live saiu o bruto em que estão as marcações do corte."""
    return _ler(corte.layout_na_live).trechos or _trechos_do_registro(corte)


def ler_aviso(coluna: str | None) -> dict[str, Any] | None:
    """O que a última troca do bruto fez com as regiões; `None` = nada a dizer."""
    return _ler(coluna).aviso


async def prender_e_reler(db: AsyncSession, corte: Corte) -> None:
    """Pega a escrita do SQLite e só então relê: até o commit, ninguém mais grava.

    O UPDATE não muda nada; existe para a leitura seguinte não envelhecer.
    """
    await db.execute(
        update(Corte)
        .where(Corte.id == corte.id)
        .values(layout_na_live=Corte.layout_na_live)
        .execution_options(synchronize_session=False)
    )
    await db.refresh(corte, _COLUNAS)


def _em_duvida(estado: LayoutNaLive) -> bool:
    return bool((estado.aviso or {}).get("sem_registro"))


def _aviso(levadas: RegioesLevadas, sem_registro: bool = False) -> dict[str, Any] | None:
    if not levadas.sumiram and not levadas.encolheram and not sem_registro:
        return None
    return {
        "sumiram": levadas.sumiram,
        "encolheram": levadas.encolheram,
        "sem_registro": sem_registro,
    }


def _regioes(corte: Corte) -> list[dict[str, Any]]:
    return normalizar_layout_youtube(getattr(corte, "layout_youtube", None))["regioes"]


def _gravar_regioes(corte: Corte, regioes: list[dict[str, Any]]) -> None:
    # D-741: só as regiões mudam; o resto do layout segue como estava (RN-10).
    corte.layout_youtube = json.dumps(
        mesclar_no_layout_do_corte(corte.layout_youtube, {"regioes": regioes}), ensure_ascii=False
    )


def _trechos_do_registro(corte: Corte) -> list[Trecho]:
    """Os trechos do bruto no disco (D-1027); vazio sem bruto ou sem registro."""
    if not corte.arquivo_clip_path:
        return []
    bruto = resolver_do_projeto(corte.arquivo_clip_path, corte.projeto_id)
    return trechos_do_bruto.ler_trechos(bruto) or []


def trechos_de_hoje(corte: Corte) -> list[Trecho]:
    """Os trechos que o corte manda hoje, que o bruto pode ainda não ter."""
    inicio, fim = float(corte.inicio_seg or 0.0), float(corte.fim_seg or 0.0)
    try:
        desvios = [normalizar_desvio(d) for d in json.loads(corte.desvios or "[]")]
    except (ValueError, TypeError):
        desvios = []
    blocos = arranjo_blocos.reconciliar(arranjo_blocos.parse(corte.arranjo_blocos), inicio, fim)
    segmentos = arranjo_blocos.segmentos_na_ordem(blocos, inicio, fim, desvios)
    return [(s["start"], s["end"]) for s in segmentos]


def _para_json(estado: LayoutNaLive) -> str:
    return json.dumps(asdict(estado), ensure_ascii=False)


def _ler(coluna: str | None) -> LayoutNaLive:
    """A coluna lida; ilegível vira vazia, e a próxima troca parte do registro do bruto."""
    try:
        dados = json.loads(coluna or "{}") or {}
        return LayoutNaLive(
            bruto=dados.get("bruto", ""),
            trechos=_pares(dados.get("trechos", [])),
            regioes=[
                RegiaoAncorada(r["config"], _pares(r["live"]), _pares(r["visiveis"]))
                for r in dados.get("regioes", [])
            ],
            anterior=dados.get("anterior"),
            aviso=dados.get("aviso"),
            suposto=bool(dados.get("suposto")),
            comeco_suposto=bool(dados.get("comeco_suposto")),
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        return LayoutNaLive()


def _pares(valores: list) -> list[Trecho]:
    return [(float(ini), float(fim)) for ini, fim in valores]
