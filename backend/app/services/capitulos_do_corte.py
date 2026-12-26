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
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field

from app.domain.compartilhado.tempo_da_live import Trecho
from app.domain.corte.capitulos import (
    Capitulo,
    CapituloNaLive,
    capitulos_da_descricao,
    capitulos_no_video,
    da_para_prender,
    prender_a_live,
    problemas_da_lista,
    trocar_capitulos,
)
from app.models import Corte, MetadadoCorte
from app.services.regioes_do_bruto import prender_e_reler, trechos_de_agora, trechos_de_hoje
from app.services.render.origem_dos_artefatos import trechos_do_final
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

# O resultado da IA leva junto de que trechos era a fala que ela leu.
TRECHOS_LIDOS = "trechos_lidos"
CONFIRA = "confira antes de publicar, porque não se sabe se seguem o vídeo pronto"
# Em bytes, que é como a API do YouTube conta (`snippet.description`).
LIMITE_DA_DESCRICAO = 5000


@dataclass
class _NaLive:
    """O que a coluna guarda. `trechos` vazio = não se sabe em que tempo a descrição está."""

    trechos: list[Trecho] = field(default_factory=list)
    presos: list[CapituloNaLive] = field(default_factory=list)
    # As linhas de antes da última troca que as mudou, para reconhecer a tela que não a viu.
    antes: list[Capitulo] = field(default_factory=list)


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
    lidos = resultado.get(TRECHOS_LIDOS) or []
    corte = await db.get(Corte, corte_id)
    if not corte or not lidos or not capitulos_da_descricao(descricao):
        meta.capitulos_na_live = ""
        return
    await prender_e_reler(db, corte)
    _levar(meta, _NaLive(trechos=lidos), trechos_de_agora(corte) or lidos)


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
        meta.capitulos_na_live = ""
        return
    presos = prender_a_live(escritos, estado.trechos, estado.presos)
    no_video = capitulos_no_video(presos, novos)
    if not no_video:
        # Nada do que os capítulos cobriam está no vídeo: ficam as linhas, e o "confira".
        meta.capitulos_na_live = ""
        return
    meta.descricao_youtube = trocar_capitulos(descricao, no_video)
    # Sem mudança não há tela atrasada: o texto igual ao de antes é o operador voltando atrás.
    mudou = capitulos_da_descricao(meta.descricao_youtube) != escritos
    registro = _NaLive(list(novos), presos, escritos if mudou else estado.antes)
    meta.capitulos_na_live = json.dumps(asdict(registro), ensure_ascii=False)


async def descricao_da_tela(db: AsyncSession, meta: MetadadoCorte, texto: str) -> str:
    """A descrição que o operador salvou, com os capítulos de agora.

    A tela aberta durante a troca do bruto manda o texto com as linhas antigas, intocadas:
    gravá-las desfaria a conta. Linha que o operador mudou passa como veio.

    Prende a escrita antes de reler: a troca pode estar gravando agora, e o lido antes dela
    não a conhece.
    """
    await db.execute(
        update(MetadadoCorte)
        .where(MetadadoCorte.id == meta.id)
        .values(capitulos_na_live=MetadadoCorte.capitulos_na_live)
        .execution_options(synchronize_session=False)
    )
    await db.refresh(meta, ["descricao_youtube", "capitulos_na_live"])
    antes = _ler(meta.capitulos_na_live).antes
    if antes and capitulos_da_descricao(texto) == antes:
        return trocar_capitulos(texto, capitulos_da_descricao(meta.descricao_youtube or ""))
    return texto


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
    duracao = sum(fim - inicio for inicio, fim in do_final)
    if do_final == estado.trechos:
        return DescricaoDoFinal(texto, confira=False, duracao_seg=duracao)
    presos = prender_a_live(escritos, estado.trechos, estado.presos)
    no_video = capitulos_no_video(presos, do_final)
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


def avisos_dos_capitulos(descricao: str | None, duracao_seg: float | None) -> list[str]:
    """Por que o YouTube não mostraria os capítulos desta descrição."""
    return problemas_da_lista(capitulos_da_descricao(descricao or ""), duracao_seg or None)


def _ler(coluna: str | None) -> _NaLive:
    try:
        dados = json.loads(coluna or "{}")
        return _NaLive(
            trechos=[(float(i), float(f)) for i, f in dados.get("trechos", [])],
            presos=[
                CapituloNaLive(p["titulo"], tuple((float(i), float(f)) for i, f in p["live"]))
                for p in dados.get("presos", [])
            ],
            antes=[Capitulo(c["inicio_seg"], c["titulo"]) for c in dados.get("antes", [])],
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        return _NaLive()
