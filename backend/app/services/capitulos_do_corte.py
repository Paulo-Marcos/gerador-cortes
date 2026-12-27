"""Os capítulos da descrição na troca do bruto, na geração e na publicação (RN-74).

A regra mora em `domain/corte/capitulos`. Aqui se guarda, em `MetadadoCorte.capitulos_na_live`,
de que trechos saiu o vídeo em cujo tempo a descrição está, e o que cada capítulo cobre na
live. A descrição segue no tempo do bruto de agora; a que sobe vai no tempo do vídeo final,
que pode ser de um bruto anterior.

Sem o registro (descrição escrita antes desta coluna, ou à mão), nada é convertido: a
publicação só pede para conferir.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, replace

from app.domain.compartilhado.tempo_da_live import Trecho
from app.domain.corte.capitulos import (
    MINIMO_DE_CAPITULOS,
    Capitulo,
    CapituloNaLive,
    capitulos_da_descricao,
    capitulos_mostrados,
    da_para_prender,
    por_capitulos,
    prender_a_live,
    problemas_da_lista,
    trocar_capitulos,
)
from app.domain.corte.capitulos_por_ponto import CapitulosRecusados
from app.models import Corte, MetadadoCorte
from app.services.regioes_do_bruto import prender_e_reler, trechos_de_agora, trechos_de_hoje
from app.services.render.origem_dos_artefatos import trechos_do_final
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

# O resultado da IA leva junto de que trechos era a fala que ela leu.
TRECHOS_LIDOS = "trechos_lidos"
# O que cada capítulo cobre na live, com as frações de segundo que a linha escrita não tem.
PRESOS_NA_FALA = "presos_na_fala"
# Por que os capítulos da resposta não serviram; a descrição fica sem eles.
RECUSA = "capitulos_recusados"
CONFIRA = "confira antes de publicar, porque não se sabe se seguem o vídeo pronto"
# Em bytes, que é como a API do YouTube conta (`snippet.description`).
LIMITE_DA_DESCRICAO = 5000
# Quantas listas trocadas o registro lembra.
LISTAS_QUE_VOLTAM = 20


@dataclass
class _Volta:
    """Uma lista que saiu a pedido do operador, e o que se sabia do tempo dela."""

    linhas: list[Capitulo]
    trechos: list[Trecho]
    presos: list[CapituloNaLive]
    # Por que o conserto não deu nela; vazio = ele não falhou.
    recusa: str


@dataclass
class _NaLive:
    """O que a coluna guarda. `trechos` vazio = não se sabe em que tempo a descrição está."""

    trechos: list[Trecho] = field(default_factory=list)
    presos: list[CapituloNaLive] = field(default_factory=list)
    # As linhas de antes da última troca que as mudou, para reconhecer a tela que não a viu.
    antes: list[Capitulo] = field(default_factory=list)
    # Por que não há capítulos, ou por que o conserto não deu; vazio = nada a dizer.
    recusa: str = ""
    # As linhas que o conserto já tentou acertar: as mesmas não são pagas outra vez.
    tentadas: list[Capitulo] = field(default_factory=list)
    # As listas que o Regerar e o "Refazer capítulos" trocaram: o Desfazer da tela pode trazer
    # qualquer uma, e o que se sabia dela volta junto.
    voltas: list[_Volta] = field(default_factory=list)

    def guardar(self, linhas: list[Capitulo]) -> list[_Volta]:
        """As voltas, com a lista `linhas`, que está saindo agora."""
        if not linhas:
            return self.voltas
        recusa = self.recusa if linhas == self.tentadas else ""
        outras = [volta for volta in self.voltas if volta.linhas != linhas]
        volta = _Volta(linhas, self.trechos, self.presos, recusa)
        return [*outras, volta][-LISTAS_QUE_VOLTAM:]


@dataclass(frozen=True)
class DescricaoDoFinal:
    texto: str
    # Há capítulos e falta registro para saber se eles seguem este vídeo.
    confira: bool
    # Quanto dura o vídeo, pelo registro dele; `None` = não se sabe.
    duracao_seg: float | None = None

    def problemas_dos_capitulos(self, duracao_medida: float | None = None) -> list[str]:
        problemas = avisos_dos_capitulos(self.texto, duracao_medida or self.duracao_seg)
        return [CONFIRA, *problemas] if self.confira else problemas

    def problema_do_tamanho(self) -> str:
        sobra = len(self.texto.encode()) - LIMITE_DA_DESCRICAO
        if sobra <= 0:
            return ""
        return f"a descrição passa do limite do YouTube em {sobra} (letra com acento conta 2)"


def trechos_lidos(corte: Corte) -> list[Trecho]:
    """De que trechos é a transcrição do corte agora: ela segue a edição, e não o bruto."""
    return trechos_de_hoje(corte)


async def prender_os_da_ia(
    db: AsyncSession, corte_id: str, meta: MetadadoCorte, descricao: str, resultado: dict
) -> None:
    """Prende à live os capítulos recém-gerados e os põe no tempo do bruto de agora.

    O bruto pode ter saído enquanto a IA pensava, com outros trechos. Com a escrita presa,
    ou esta gravação vê o bruto novo, ou a troca dele vê estes capítulos.
    """
    if meta.descricao_youtube != descricao:
        return  # a do operador ficou (D-1043): o registro dela também
    voltas = await _com_a_que_sai(db, meta, descricao)
    if resultado.get(RECUSA):
        meta.capitulos_na_live = _para_json(_NaLive(recusa=resultado[RECUSA], voltas=voltas))
        return
    lidos = resultado.get(TRECHOS_LIDOS) or []
    corte = await db.get(Corte, corte_id)
    if not corte or not lidos or not capitulos_da_descricao(descricao):
        meta.capitulos_na_live = _para_json(_NaLive(voltas=voltas))
        return
    await prender_e_reler(db, corte)
    estado = _NaLive(trechos=lidos, presos=resultado.get(PRESOS_NA_FALA) or [], voltas=voltas)
    _levar(meta, estado, trechos_de_agora(corte) or lidos)


async def _com_a_que_sai(db: AsyncSession, meta: MetadadoCorte, nova: str) -> list[_Volta]:
    """As voltas, com a lista que o Regerar está trocando: ela só existe ainda no banco."""
    with db.no_autoflush:
        consulta = select(MetadadoCorte.descricao_youtube).where(MetadadoCorte.id == meta.id)
        saindo = capitulos_da_descricao(await db.scalar(consulta) or "")
    estado = _ler(meta.capitulos_na_live)
    return estado.voltas if saindo == capitulos_da_descricao(nova) else estado.guardar(saindo)


async def levar_os_capitulos(db: AsyncSession, corte: Corte) -> None:
    """Põe os capítulos no tempo do bruto que acabou de sair.

    Depois de `levar_as_regioes`, na mesma transação e com a escrita já presa.
    """
    consulta = select(MetadadoCorte).where(MetadadoCorte.corte_id == corte.id)
    meta = await db.scalar(consulta.execution_options(populate_existing=True))
    if meta is None:
        return
    estado = _ler(meta.capitulos_na_live)
    novos = trechos_de_agora(corte)
    if estado.trechos and novos:
        _levar(meta, estado, novos)


def _levar(meta: MetadadoCorte, estado: _NaLive, novos: Sequence[Trecho]) -> None:
    descricao = meta.descricao_youtube or ""
    escritos = capitulos_da_descricao(descricao)
    if not da_para_prender(escritos, estado.trechos):
        meta.capitulos_na_live = _sem_registro(estado)
        return
    presos = prender_a_live(escritos, estado.trechos, estado.presos)
    no_video = capitulos_mostrados(presos, novos)
    if not no_video:
        # Nada do que os capítulos cobriam está no vídeo: ficam as linhas, e o "confira".
        meta.capitulos_na_live = _sem_registro(estado)
        return
    meta.descricao_youtube = trocar_capitulos(descricao, no_video)
    # Sem mudança não há tela atrasada: o texto igual ao de antes é o operador voltando atrás.
    mudou = capitulos_da_descricao(meta.descricao_youtube) != escritos
    antes = escritos if mudou else estado.antes
    meta.capitulos_na_live = _para_json(
        replace(estado, trechos=list(novos), presos=presos, antes=antes)
    )


def _sem_registro(estado: _NaLive) -> str:
    """Não se sabe mais o tempo das linhas; o conserto que já não deu nelas não se esquece."""
    recusa = estado.recusa if estado.tentadas else ""
    return _para_json(_NaLive(recusa=recusa, tentadas=estado.tentadas, voltas=estado.voltas))


async def descricao_da_tela(db: AsyncSession, meta: MetadadoCorte, texto: str) -> str:
    """A descrição que o operador salvou, com os capítulos de agora.

    A tela aberta durante a troca do bruto manda o texto com as linhas antigas, intocadas:
    gravá-las desfaria a conta. Linha que o operador mudou passa como veio.

    Prende a escrita antes de reler: a troca pode estar gravando agora, e o lido antes dela
    não a conhece.
    """
    await _prender_a_descricao(db, meta)
    estado = _ler(meta.capitulos_na_live)
    escritos = capitulos_da_descricao(texto)
    gravados = capitulos_da_descricao(meta.descricao_youtube or "")
    if estado.antes and escritos == estado.antes:
        return trocar_capitulos(texto, gravados)
    corte = await db.get(Corte, meta.corte_id)
    if not corte or not escritos or escritos == gravados:
        return texto
    volta = next((volta for volta in estado.voltas if volta.linhas == escritos), None)
    if volta:
        return _trazer_de_volta(meta, estado, volta, texto, trechos_de_agora(corte))
    if estado.trechos:
        return texto
    if gravados and {c.inicio_seg for c in escritos} <= {c.inicio_seg for c in gravados}:
        # Nenhum horário novo: quem só corrige um título não conferiu o tempo da lista.
        if estado.tentadas == gravados and len(escritos) == len(gravados):
            meta.capitulos_na_live = _para_json(replace(estado, tentadas=escritos))
        return texto
    # Quem escreveu a lista olhava o vídeo de agora: ela é dele, e está neste tempo.
    do_video = trechos_de_agora(corte) or trechos_de_hoje(corte)
    meta.capitulos_na_live = _para_json(_NaLive(trechos=do_video, voltas=estado.voltas))
    return texto


def _trazer_de_volta(
    meta: MetadadoCorte, estado: _NaLive, volta: _Volta, texto: str, de_agora: Sequence[Trecho]
) -> str:
    """O texto do Desfazer com o registro da lista dele, no tempo do bruto de agora."""
    dela = _NaLive(
        volta.trechos,
        volta.presos,
        recusa=volta.recusa,
        tentadas=volta.linhas if volta.recusa else [],
        voltas=estado.voltas,
    )
    meta.capitulos_na_live = _para_json(dela)
    if not volta.trechos or not de_agora or list(de_agora) == volta.trechos:
        return texto
    meta.descricao_youtube = texto
    _levar(meta, dela, de_agora)
    return meta.descricao_youtube


async def _prender_a_descricao(db: AsyncSession, meta: MetadadoCorte) -> None:
    """Pega a escrita e só então relê: até o commit, ninguém mais grava a descrição."""
    await db.execute(
        update(MetadadoCorte)
        .where(MetadadoCorte.id == meta.id)
        .values(capitulos_na_live=MetadadoCorte.capitulos_na_live)
        .execution_options(synchronize_session=False)
    )
    await db.refresh(meta, ["descricao_youtube", "capitulos_na_live"])


# ── O conserto e o "Refazer capítulos" ──────────────────────────────────────


@dataclass(frozen=True)
class Refeitos:
    """Os capítulos novos e os trechos em que foram achados."""

    presos: Sequence[CapituloNaLive]
    trechos: list[Trecho]
    # A lista nova entra antes dele, na descrição que não tinha nenhuma.
    creditos: str
    # O conserto roda sozinho: a tela aberta com as linhas de antes não as traz de volta.
    # No pedido do operador trazer é o "Desfazer".
    conserto: bool


def trechos_da_descricao(meta: MetadadoCorte) -> list[Trecho]:
    """De que trechos é o vídeo em cujo tempo a descrição está; vazio = não se sabe."""
    return _ler(meta.capitulos_na_live).trechos


def sem_tempo_confiavel(meta: MetadadoCorte, corte: Corte) -> bool:
    """Se há uma lista que o YouTube recusaria, ou que não se sabe em que tempo está.

    A do vídeo já publicado não: consertá-la aqui não muda o que está no YouTube. Não olha a
    fala, que a situação dos cortes não carrega.
    """
    linhas = capitulos_da_descricao(meta.descricao_youtube or "")
    estado = _ler(meta.capitulos_na_live)
    if len(linhas) < MINIMO_DE_CAPITULOS or corte.youtube_video_id or linhas == estado.tentadas:
        return False
    return not estado.trechos or bool(problemas_da_lista(linhas, _duracao(estado.trechos)))


async def anotar_a_recusa(
    db: AsyncSession, meta: MetadadoCorte, linhas: list[Capitulo], recusa: str
) -> None:
    """O conserto não deu nestas linhas: a tela diz por quê, e ele não se repete sozinho."""
    await _prender_a_descricao(db, meta)
    estado = _ler(meta.capitulos_na_live)
    estado.recusa, estado.tentadas = recusa, linhas
    meta.capitulos_na_live = _para_json(estado)


async def gravar_os_refeitos(
    db: AsyncSession, corte: Corte, meta: MetadadoCorte, lidas: list[Capitulo], novos: Refeitos
) -> bool:
    """Troca as linhas `lidas` pelas novas, no tempo do bruto de agora; `False` se elas mudaram."""
    await _prender_a_descricao(db, meta)
    await prender_e_reler(db, corte)
    descricao = meta.descricao_youtube or ""
    if capitulos_da_descricao(descricao) != lidas:
        return False
    do_bruto = trechos_de_agora(corte) or novos.trechos
    no_video = capitulos_mostrados(novos.presos, do_bruto)
    problemas = problemas_da_lista(no_video, _duracao(do_bruto))
    if not no_video or problemas:
        raise CapitulosRecusados("; ".join(problemas) or "nenhum capítulo cai no bruto de agora")
    if novos.conserto and (fora := _fora_de(no_video, lidas)):
        raise CapitulosRecusados(f'"{fora}" ficou num trecho que o bruto não mostrava')
    meta.descricao_youtube = por_capitulos(descricao, no_video, antes_de=novos.creditos)
    estado = _ler(meta.capitulos_na_live)
    registro = _NaLive(do_bruto, list(novos.presos), voltas=estado.voltas)
    if novos.conserto:
        registro.antes = lidas
    else:
        registro.voltas = estado.guardar(lidas)
    meta.capitulos_na_live = _para_json(registro)
    return True


def _fora_de(no_video: Sequence[Capitulo], lidas: Sequence[Capitulo]) -> str:
    """O primeiro título da lista que o vídeo não mostraria; vazio = estão todos."""
    faltam = Counter(c.titulo for c in lidas) - Counter(c.titulo for c in no_video)
    return next(iter(faltam), "")


def descricao_do_final(meta: MetadadoCorte, corte: Corte) -> DescricaoDoFinal:
    """A descrição no tempo do `video.mp4` que vai subir, lido do registro dele."""
    texto = meta.descricao_youtube or ""
    escritos = capitulos_da_descricao(texto)
    if not escritos:
        return DescricaoDoFinal(texto, confira=False)
    estado = _ler(meta.capitulos_na_live)
    do_final = trechos_do_final(corte)
    if not do_final or not estado.trechos or not da_para_prender(escritos, estado.trechos):
        return DescricaoDoFinal(texto, confira=True)
    duracao = _duracao(do_final)
    if do_final == estado.trechos:
        return DescricaoDoFinal(texto, confira=False, duracao_seg=duracao)
    presos = prender_a_live(escritos, estado.trechos, estado.presos)
    no_video = capitulos_mostrados(presos, do_final)
    if not no_video:
        return DescricaoDoFinal(texto, confira=True)
    no_tempo_dele = trocar_capitulos(texto, no_video)
    return DescricaoDoFinal(no_tempo_dele, confira=False, duracao_seg=duracao)


def avisos_do_envio(meta: MetadadoCorte | None, corte: Corte) -> list[str]:
    """O que a tela diz antes de publicar, sem bloquear."""
    if meta is None:
        return []
    final = descricao_do_final(meta, corte)
    capitulos = [f"capítulos: {problema}" for problema in final.problemas_dos_capitulos()]
    tamanho = final.problema_do_tamanho()
    return [*capitulos, tamanho] if tamanho else capitulos


def avisos_da_tela(meta: MetadadoCorte, corte: Corte | None) -> list[str]:
    """Por que a descrição como está não teria capítulos no YouTube.

    A duração é a do vídeo em cujo tempo as linhas estão. A do bruto no disco só vale sem
    registro: com um trecho mexido depois dele, ela acusava uma lista certa.
    """
    estado = _ler(meta.capitulos_na_live)
    if not capitulos_da_descricao(meta.descricao_youtube or ""):
        # O motivo do conserto é das linhas que ele tentou, e elas não estão mais aqui.
        return [estado.recusa] if estado.recusa and not estado.tentadas else []
    duracao = _duracao(estado.trechos) or (corte.duracao_clip_seg if corte else None)
    return avisos_dos_capitulos(meta.descricao_youtube, duracao)


def conserto_que_nao_deu(meta: MetadadoCorte) -> str:
    """Por que as linhas de agora continuam sem um tempo confiável; vazio = nada a dizer."""
    estado = _ler(meta.capitulos_na_live)
    linhas = capitulos_da_descricao(meta.descricao_youtube or "")
    return estado.recusa if linhas and linhas == estado.tentadas else ""


def _duracao(trechos: Sequence[Trecho]) -> float:
    return sum(fim - inicio for inicio, fim in trechos)


def avisos_dos_capitulos(descricao: str | None, duracao_seg: float | None) -> list[str]:
    """Por que o YouTube não mostraria os capítulos desta descrição."""
    return problemas_da_lista(capitulos_da_descricao(descricao or ""), duracao_seg or None)


def _para_json(estado: _NaLive) -> str:
    return "" if estado == _NaLive() else json.dumps(asdict(estado), ensure_ascii=False)


def _capitulos(linhas: list[dict]) -> list[Capitulo]:
    return [Capitulo(c["inicio_seg"], c["titulo"]) for c in linhas]


def _trechos(dados: dict) -> list[Trecho]:
    return [(float(i), float(f)) for i, f in dados.get("trechos", [])]


def _presos(dados: dict) -> list[CapituloNaLive]:
    return [
        CapituloNaLive(p["titulo"], tuple((float(i), float(f)) for i, f in p["live"]))
        for p in dados.get("presos", [])
    ]


def _ler(coluna: str | None) -> _NaLive:
    try:
        dados = json.loads(coluna or "{}")
        return _NaLive(
            trechos=_trechos(dados),
            presos=_presos(dados),
            antes=_capitulos(dados.get("antes", [])),
            recusa=str(dados.get("recusa") or ""),
            tentadas=_capitulos(dados.get("tentadas", [])),
            voltas=[
                _Volta(_capitulos(v["linhas"]), _trechos(v), _presos(v), str(v["recusa"]))
                for v in dados.get("voltas", [])
            ],
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        return _NaLive()
