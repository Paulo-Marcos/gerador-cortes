"""Os shorts na troca do bruto, na edição e na publicação (RN-73).

A regra mora em `domain/short/janela_na_live`. Aqui se guarda, em `Short.na_live`, a âncora
de cada fatia na live, em que bruto a janela está, a janela anterior, e que fala o vídeo
pronto mostra. As colunas `inicio_seg`, `fim_seg` e `segmentos` seguem no tempo do bruto:
a régua e o render leem como sempre.

O vídeo pronto e o que já foi publicado não são tocados: a janela muda para que um render
novo tire a mesma fala, e a tela avisa quando o vídeo ainda mostra um trecho removido.

Fora do `shorts.py`, que está no teto da catraca de tamanho (D-771).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

from app.domain.compartilhado.tempo_da_live import (
    Trecho,
    instante_na_live,
    para_bruto,
    para_live,
    tocado,
)
from app.domain.short import segmentos_short
from app.domain.short.janela_na_live import (
    FatiaNaLive,
    levar_ao_novo_bruto,
    mostra,
    onde_estava,
    tem_removido,
)
from app.domain.short.shorts import ResultadoSugestoes, sem_repetir_existentes
from app.models import Corte, MetadadoShort, Short, ShortSnapshot, StatusShort
from app.services.regioes_do_bruto import (
    TrocaDoBruto,
    prender_e_reler,
    trechos_de_agora,
    ultima_troca,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

SAIU_DO_CORTE = (
    "O trecho deste short saiu do corte. Devolva o trecho ao corte ou marque outro na régua."
)
TELA_ANTIGA = (
    "O bruto deste corte mudou desde que esta tela abriu. Recarregue a página e marque de novo."
)
# Início, fim e fatias como a tela mandou; `None` = não mexeu.
JanelaDaTela = tuple[float | None, float | None, list[dict] | None]
# O arquivo do quadro tirado do vídeo; a arte desenhada tem outro nome.
QUADRO_DA_CAPA = "capa.jpg"
_JANELA = ["inicio_seg", "fim_seg", "segmentos", "na_live"]


@dataclass
class ShortNaLive:
    """O que a coluna `na_live` guarda."""

    bruto: str = ""
    fatias: list[FatiaNaLive] = field(default_factory=list)
    # A janela antes da última troca: a tela atrasada manda só a borda que mexeu.
    anteriores: list[Trecho] = field(default_factory=list)
    # A fala que o vídeo pronto mostra, e quanto ele dura.
    video: list[Trecho] = field(default_factory=list)
    video_seg: float = 0.0
    video_tem_removido: bool = False
    # A fala que a prévia mostra.
    previa: list[Trecho] = field(default_factory=list)
    previa_tem_removido: bool = False
    # De que ponto da live saiu o quadro da capa; vazio = arte desenhada.
    capa: float | None = None
    # Não se sabe de que fala saiu a janela, até remarcar; nem o que mostram os arquivos,
    # até serem refeitos.
    sem_registro: bool = False
    video_sem_registro: bool = False
    previa_sem_registro: bool = False
    capa_sem_registro: bool = False


async def levar_os_shorts(db: AsyncSession, corte: Corte) -> None:
    """Põe os shorts do corte no tempo do bruto que acabou de sair.

    Logo depois de `levar_as_regioes`, na mesma transação e com a escrita já presa: a
    edição salva durante a geração está no tempo do bruto antigo e entra na conta.
    """
    troca = ultima_troca(corte)
    consulta = select(Short).where(Short.corte_id == corte.id)
    relidos = await db.stream_scalars(consulta.execution_options(populate_existing=True))
    for short in [short async for short in relidos]:
        _levar(short, troca)
    if troca.antigos:
        await _prender_as_propostas(db, corte.id, troca.antigos)


def _levar(short: Short, troca: TrocaDoBruto) -> None:
    estado = _ler(short.na_live)
    janelas = janelas_de(short)
    estado.bruto, estado.anteriores = troca.bruto, janelas
    _anotar_a_origem(estado, short, troca.antigos)
    if troca.antigos:
        levada = levar_ao_novo_bruto(janelas, estado.fatias, troca.antigos, troca.novos)
        if levada.janelas != janelas:
            _gravar_janelas(short, levada.janelas, onde_estava(levada.fatias, troca.novos))
        estado.fatias = levada.fatias
    estado.video_tem_removido = bool(short.arquivo_short_path) and tem_removido(
        estado.video, troca.novos
    )
    estado.previa_tem_removido = tem_removido(estado.previa, troca.novos)
    short.na_live = _para_json(estado)
    # A troca do bruto não é edição do short: a data ordena o que o operador mexeu.
    flag_modified(short, "atualizado_em")


async def guardar_os_novos(db: AsyncSession, corte_id: str, novos: Sequence[Short]) -> None:
    """Grava os shorts recém-criados, à mão ou pela IA.

    Entre a junção com um corte de bruto antigo e o bruto novo, a tela ainda mostra o de
    antes: o short nasce em dúvida, e só conferir em cima do bruto novo a tira.
    """
    corte = await db.get(Corte, corte_id)
    if corte and ultima_troca(corte).comeca_suposto:
        for short in novos:
            short.na_live = _para_json(ShortNaLive(sem_registro=True))
    db.add_all(novos)


async def marcar_a_juncao(db: AsyncSession, conhecidos: dict[str, list[Trecho]]) -> None:
    """Antes de os shorts mudarem de corte, enquanto se sabe de que bruto é cada um.

    `conhecidos` = de que trechos saiu o bruto de cada corte, pelo id; vazio = não se sabe.
    """
    for short in await db.scalars(select(Short).where(Short.corte_id.in_(conhecidos))):
        estado = _ler(short.na_live)
        _anotar_a_origem(estado, short, conhecidos[short.corte_id])
        short.na_live = _para_json(estado)
        # Juntar não é editar o short.
        flag_modified(short, "atualizado_em")


def _anotar_a_origem(estado: ShortNaLive, short: Short, trechos: Sequence[Trecho]) -> None:
    if janelas_de(short) and not trechos:
        # Bruto de antes do registro dos trechos: não há como saber de onde a janela veio.
        # As trocas seguintes não tiram a dúvida, porque partem desta janela.
        estado.fatias, estado.sem_registro = [], True
    _anotar_o_video_antigo(estado, short, trechos)


def _anotar_o_video_antigo(estado: ShortNaLive, short: Short, trechos: Sequence[Trecho]) -> None:
    """O vídeo e a prévia de antes desta coluna mostram o que a janela cobre, enquanto ela
    não muda."""
    if short.arquivo_previa_path and not estado.previa and not estado.previa_sem_registro:
        estado.previa = [] if estado.sem_registro else _fala_de(janelas_de(short), trechos)
        estado.previa_sem_registro = not estado.previa
    if not short.arquivo_short_path or estado.video or estado.video_sem_registro:
        return
    janelas = janelas_de(short)
    estado.video_seg = estado.video_seg or _soma(janelas)
    if trechos:
        estado.video = _fala_de(janelas, trechos)
    else:
        estado.video_sem_registro = True


async def _prender_as_propostas(db: AsyncSession, corte_id: str, trechos: Sequence[Trecho]) -> None:
    """A proposta congelada de antes da coluna, presa à live na primeira troca."""
    sem_ancora = select(ShortSnapshot).where(
        ShortSnapshot.corte_id == corte_id, ShortSnapshot.na_live == ""
    )
    for proposta in [p async for p in await db.stream_scalars(sem_ancora)]:
        proposta.na_live = ancorar_proposta(proposta.inicio_seg, proposta.fim_seg, trechos)


def ancorar_proposta(inicio_seg: float, fim_seg: float, trechos: Sequence[Trecho]) -> str:
    """A coluna `ShortSnapshot.na_live`; vazia quando não se sabe de que trechos saiu."""
    return json.dumps(para_live(inicio_seg, fim_seg, trechos)) if trechos else ""


def proposta_no_bruto_de_agora(
    proposta: ShortSnapshot, short: Short | None, trechos: Sequence[Trecho]
) -> Trecho:
    """Onde a janela proposta estaria hoje: o que o corte tirou não é mão do operador."""
    original = (proposta.inicio_seg or 0.0, proposta.fim_seg or 0.0)
    if not proposta.na_live or not trechos or short is None:
        return original
    visiveis = para_bruto(_pares(json.loads(proposta.na_live)), trechos)
    if visiveis:
        return visiveis[0][0], visiveis[-1][1]
    return (short.inicio_seg, short.inicio_seg) if not janelas_de(short) else original


async def levar_a_marcada(
    db: AsyncSession, short: Short, marcada: JanelaDaTela, bruto: str | None
) -> JanelaDaTela:
    """A janela que a tela mandou, no tempo do bruto de agora.

    A tela que ainda não viu a troca marcou sobre o bruto anterior: a janela dela vai para
    o de agora uma vez só. Levanta `ValueError` se o trecho marcado saiu do corte.
    """
    if all(valor is None for valor in marcada):
        return marcada
    corte = await db.get(Corte, short.corte_id)
    if corte is None:
        return marcada
    await prender_e_reler(db, corte)
    await db.refresh(short, _JANELA)
    estado, troca = _ler(short.na_live), ultima_troca(corte)
    if troca.novos:
        _anotar_o_video_antigo(estado, short, troca.novos)
    elif short.arquivo_short_path:
        estado.video_seg = estado.video_seg or duracao_da_janela(short)
    # Quem remarcou já conferiu, se havia bruto para olhar.
    estado.sem_registro = estado.sem_registro and troca.suposto
    short.na_live = _para_json(estado)
    if _e_o_de_agora(bruto, corte, troca):
        return marcada
    if bruto != troca.anterior or not troca.antigos:
        raise ValueError(TELA_ANTIGA)
    marcadas = _marcadas_no_anterior(marcada, estado)
    if not marcadas:
        return marcada
    levadas = levar_ao_novo_bruto(marcadas, [], troca.antigos, troca.novos).janelas
    if not levadas:
        raise ValueError(SAIU_DO_CORTE)
    return None, None, [{"inicio_seg": ini, "fim_seg": fim} for ini, fim in levadas]


def _marcadas_no_anterior(marcada: JanelaDaTela, estado: ShortNaLive) -> list[Trecho]:
    """A janela inteira no tempo do bruto anterior; vazia = deixa a validação recusar."""
    inicio_seg, fim_seg, segmentos = marcada
    if segmentos:
        return [(s.inicio_seg, s.fim_seg) for s in segmentos_short.de_json(segmentos)]
    if not estado.anteriores or (len(estado.anteriores) > 1 and segmentos is None):
        return []
    ini = min(i for i, _ in estado.anteriores) if inicio_seg is None else inicio_seg
    fim = max(f for _, f in estado.anteriores) if fim_seg is None else fim_seg
    return [(float(ini), float(fim))] if 0 <= ini < fim else []


async def janela_no_bruto_de_agora(
    db: AsyncSession, corte: Corte, inicio_seg: float, fim_seg: float, bruto: str | None
) -> Trecho:
    """A janela do short criado à mão, marcada sobre `bruto`, no tempo do de agora."""
    await prender_e_reler(db, corte)
    troca = ultima_troca(corte)
    if _e_o_de_agora(bruto, corte, troca) or not 0 <= inicio_seg < fim_seg:
        return inicio_seg, fim_seg
    if bruto != troca.anterior or not troca.antigos:
        raise ValueError(TELA_ANTIGA)
    levadas = levar_ao_novo_bruto([(inicio_seg, fim_seg)], [], troca.antigos, troca.novos).janelas
    if not levadas:
        raise ValueError(SAIU_DO_CORTE)
    return levadas[0][0], levadas[-1][1]


async def so_as_novas(
    db: AsyncSession, corte_id: str, resultado: ResultadoSugestoes, bruto: str
) -> tuple[ResultadoSugestoes, list[Trecho]]:
    """As sugestões que entram na fila, no tempo do bruto de agora, e os trechos dele.

    `bruto` = o que a IA leu.

    A IA leva minutos: se o bruto foi trocado enquanto ela pensava, a janela dela está no
    tempo do anterior. A que repete a fala de um candidato cai (RN-41): com todas as
    janelas no mesmo bruto, comparar aqui, fatia a fatia, é comparar na live.
    """
    corte = await db.get(Corte, corte_id)
    if corte is None:
        return resultado, []
    await prender_e_reler(db, corte)
    troca = ultima_troca(corte)
    if not _e_o_de_agora(bruto, corte, troca):
        # Trocado duas vezes enquanto a IA pensava: do anterior do anterior não há conta.
        antigos = troca.antigos if bruto == troca.anterior else []
        resultado = _levar_sugestoes(resultado, antigos, troca.novos)
    shorts = await db.scalars(select(Short).where(Short.corte_id == corte.id))
    existentes = [janela for short in shorts for janela in janelas_de(short)]
    return sem_repetir_existentes(resultado, existentes), troca.novos


def _e_o_de_agora(bruto: str | None, corte: Corte, troca: TrocaDoBruto) -> bool:
    """`bruto` é o vigente? Sem troca registrada, só pode ser."""
    return not bruto or not troca.bruto or bruto in (troca.bruto, corte.arquivo_clip_path)


def _levar_sugestoes(
    resultado: ResultadoSugestoes, antigos: list[Trecho], novos: list[Trecho]
) -> ResultadoSugestoes:
    novas, descartes = [], list(resultado.descartes)
    for sugestao in resultado.sugestoes:
        janela = [(sugestao.inicio_seg, sugestao.fim_seg)]
        levadas = levar_ao_novo_bruto(janela, [], antigos, novos).janelas
        if len(levadas) == 1:
            ini, fim = levadas[0]
            novas.append(replace(sugestao, inicio_seg=ini, fim_seg=fim))
        else:
            descartes.append(f"{sugestao.titulo!r}: o trecho mudou no corte enquanto a IA propunha")
    return ResultadoSugestoes(sugestoes=novas, descartes=descartes)


def andar_a_ancora(coluna: str | None, comeca_em: float) -> str:
    """A âncora do short do corte absorvido, no bruto juntado: na live, ela não muda."""
    estado = _ler(coluna)
    estado.fatias = [
        FatiaNaLive(
            fatia.live,
            [(round(i + comeca_em, 3), round(f + comeca_em, 3)) for i, f in fatia.visiveis],
        )
        for fatia in estado.fatias
    ]
    estado.anteriores = []
    return _para_json(estado)


async def gravar_o_que_mostra(
    db: AsyncSession, short: Short, cortes: Sequence[Trecho], *, final: bool
) -> None:
    """Anota que fala mostra o arquivo que acabou de sair; `cortes` = o que o render recortou."""
    corte = await db.get(Corte, short.corte_id)
    if corte:
        # A capa pode ter sido trocada enquanto o render terminava.
        await prender_e_reler(db, corte)
        await db.refresh(short, ["na_live"])
    trechos = trechos_de_agora(corte) if corte else []
    fala = _fala_de(cortes, trechos)
    estado = _ler(short.na_live)
    if final:
        # O vídeo que sai de cena, se é de antes desta coluna: é dele o quadro da capa.
        _anotar_o_video_antigo(estado, short, trechos)
        await _situar_a_capa_antiga(db, short, estado)
        estado.video, estado.video_seg = fala, _soma(cortes)
        estado.video_tem_removido = estado.video_sem_registro = False
    elif fala or estado.previa:
        estado.previa, estado.previa_tem_removido = fala, False
        estado.previa_sem_registro = not fala
    else:
        return
    short.na_live = _para_json(estado)


async def _situar_a_capa_antiga(db: AsyncSession, short: Short, estado: ShortNaLive) -> None:
    """O quadro de antes desta coluna, enquanto se sabe de que vídeo ele saiu.

    A chance é uma só: do vídeo seguinte em diante, a conta cairia no vídeo errado.
    """
    if estado.capa is not None or estado.capa_sem_registro:
        return
    consulta = select(MetadadoShort).where(MetadadoShort.short_id == short.id)
    # Os metadados vieram com o short, lido antes de prender a escrita.
    capa = await db.scalar(consulta.execution_options(populate_existing=True))
    if capa is None or Path(capa.capa_path or "").name != QUADRO_DA_CAPA:
        return
    estado.capa = instante_na_live(float(capa.capa_instante_seg or 0.0), estado.video)
    estado.capa_sem_registro = estado.capa is None


def ponto_da_capa(short: Short, instante: float) -> float | None:
    """De que ponto da live é o quadro tirado aos `instante` segundos do vídeo pronto."""
    return instante_na_live(instante, _ler(short.na_live).video)


async def gravar_a_capa(db: AsyncSession, short_id: str, ponto: float | None) -> None:
    """Anota de onde saiu a capa; `None` = arte desenhada, que não saiu de vídeo nenhum."""
    short = await db.get(Short, short_id)
    corte = await db.get(Corte, short.corte_id) if short else None
    if short is None or corte is None:
        return
    await prender_e_reler(db, corte)
    await db.refresh(short, ["na_live", "atualizado_em"])
    estado = _ler(short.na_live)
    estado.capa, estado.capa_sem_registro = ponto, False
    short.na_live = _para_json(estado)
    # Escolher a capa não é editar o short.
    flag_modified(short, "atualizado_em")


def ler_aviso(short: Short) -> dict[str, Any] | None:
    """O que o operador precisa saber deste short antes de usá-lo; `None` = nada."""
    estado = _ler(short.na_live)
    aviso = {
        "fora_do_corte": bool(estado.fatias) and not janelas_de(short),
        "video_tem_removido": bool(short.arquivo_short_path) and estado.video_tem_removido,
        # O cartão do renderizado mostra o vídeo, e não a prévia.
        "previa_tem_removido": estado.previa_tem_removido
        and short.status != StatusShort.RENDERIZADO,
        "capa_fora_do_video": estado.capa is not None
        and bool(estado.video)
        and not mostra(estado.video, estado.capa),
        "sem_registro": estado.sem_registro,
        "video_sem_registro": bool(short.arquivo_short_path) and estado.video_sem_registro,
    }
    return aviso if any(aviso.values()) else None


def ler_bruto(short: Short, corte: Corte | None) -> str:
    """Em que bruto a janela está. A tela devolve isto junto da janela que marcou."""
    return _ler(short.na_live).bruto or (corte and corte.arquivo_clip_path) or ""


def por_que_nao_ha_janela(short: Short) -> str:
    """O motivo de recusar o short sem o que tocar."""
    return (
        SAIU_DO_CORTE if _ler(short.na_live).fatias else "O short tem intervalo vazio ou invertido."
    )


def duracao_da_janela(short: Short) -> float:
    """Quanto tempo de vídeo o short tem: com colagem, a soma; sem, o span (D-604)."""
    return _soma(janelas_de(short))


def duracao_do_video(short: Short) -> float:
    """Quanto dura o vídeo pronto; sem registro dele, a da janela."""
    return _ler(short.na_live).video_seg or duracao_da_janela(short)


def janelas_de(short: Short) -> list[Trecho]:
    """O que o short toca no bruto, na ordem; vazio quando o trecho dele saiu do corte."""
    efetivos = segmentos_short.para_ffmpeg(
        segmentos_short.de_json(short.segmentos),
        inicio_seg=float(short.inicio_seg or 0.0),
        fim_seg=float(short.fim_seg or 0.0),
    )
    return [(ini, fim) for ini, fim in efetivos if fim > ini]


def _gravar_janelas(short: Short, janelas: list[Trecho], ponto: float) -> None:
    if not janelas:
        short.inicio_seg = short.fim_seg = round(ponto, 3)
        short.segmentos = "[]"
        return
    short.inicio_seg = min(ini for ini, _ in janelas)
    short.fim_seg = max(fim for _, fim in janelas)
    # Uma fatia só é a janela única (D-604).
    fatias = [segmentos_short.Segmento(ini, fim) for ini, fim in janelas]
    short.segmentos = segmentos_short.para_json(fatias) if len(fatias) > 1 else "[]"


def _fala_de(janelas: Sequence[Trecho], trechos: Sequence[Trecho]) -> list[Trecho]:
    return [pedaco for ini, fim in janelas for pedaco in tocado(ini, fim, trechos)]


def _soma(janelas: Sequence[Trecho]) -> float:
    return round(sum(fim - ini for ini, fim in janelas), 3)


def _para_json(estado: ShortNaLive) -> str:
    return json.dumps(asdict(estado), ensure_ascii=False)


def _ler(coluna: str | None) -> ShortNaLive:
    """A coluna lida; ilegível vira vazia, e a próxima troca prende a janela de novo."""
    try:
        dados = json.loads(coluna or "{}")
        fatias = [
            FatiaNaLive(_pares(f["live"]), _pares(f["visiveis"])) for f in dados.get("fatias", [])
        ]
        return ShortNaLive(
            bruto=dados.get("bruto", ""),
            fatias=fatias,
            anteriores=_pares(dados.get("anteriores", [])),
            video=_pares(dados.get("video", [])),
            video_seg=float(dados.get("video_seg", 0.0)),
            video_tem_removido=bool(dados.get("video_tem_removido")),
            previa=_pares(dados.get("previa", [])),
            previa_tem_removido=bool(dados.get("previa_tem_removido")),
            capa=None if dados.get("capa") is None else float(dados["capa"]),
            sem_registro=bool(dados.get("sem_registro")),
            video_sem_registro=bool(dados.get("video_sem_registro")),
            previa_sem_registro=bool(dados.get("previa_sem_registro")),
            capa_sem_registro=bool(dados.get("capa_sem_registro")),
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        return ShortNaLive()


def _pares(valores: list) -> list[Trecho]:
    return [(float(ini), float(fim)) for ini, fim in valores]
