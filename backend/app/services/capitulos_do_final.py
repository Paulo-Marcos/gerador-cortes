"""A descrição no tempo do `video.mp4`, e o que será feito dos capítulos ao publicar (RN-74).

O vídeo final pode ser de um bruto anterior, e o arquivo dura mais que a conta dos trechos.
Tudo se decide em `descricao_do_final`: o envio obedece, e a tela diz antes a mesma coisa.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.compartilhado.tempo_da_live import Trecho
from app.domain.corte.capitulos import (
    capitulos_da_descricao,
    capitulos_mostrados,
    prender_a_live,
    problemas_da_lista,
    sem_capitulos,
    trocar_capitulos,
)
from app.models import Corte, MetadadoCorte
from app.services.capitulos_do_corte import (
    LIMITE_DA_DESCRICAO,
    avisos_dos_capitulos,
    duracao_de,
    presos_da_descricao,
    sem_tempo_confiavel,
    trechos_da_descricao,
)
from app.services.regioes_do_bruto import trechos_de_agora
from app.services.render.origem_dos_artefatos import trechos_do_final

CONFIRA = "confira antes de publicar, porque não se sabe se seguem o vídeo pronto"
SEM_ELES = "do jeito que está, a descrição sobe sem eles"
A_CONSERTAR = [
    "o tempo deles está errado ou sem registro, e o app tenta acertar ao enviar",
    "se não der, a descrição sobe sem eles",
]
OUTRA_DURACAO = "o vídeo pronto não tem a duração que eles seguem"
SEM_MEDIDA = "não deu para medir o vídeo pronto"
# O arquivo dura mais que a soma dos trechos: cada um fecha num quadro inteiro. Um quadro, no
# máximo, por trecho, a 24 quadros por segundo; e a folga é a da ponta do vídeo.
EMENDA_MAXIMA_SEG = 1 / 24
FOLGA_SEG = 1.0


@dataclass(frozen=True)
class DescricaoDoFinal:
    """O que será feito da descrição ao publicar. O envio e a tela leem daqui, e só daqui."""

    texto: str
    # Há capítulos e falta registro para saber se eles seguem este vídeo.
    confira: bool
    # Quanto o vídeo dura no arquivo; na falta da medida, pelo registro.
    duracao_seg: float | None = None
    # O que os capítulos seguem não é o que está no arquivo, ou não se sabe.
    sobe_sem_eles: bool = False
    # Por que não sobem, quando não é a lista que está errada.
    motivo: str = ""
    # O envio tenta o conserto antes; se não der, ela sobe sem eles.
    conserta: bool = False

    @property
    def para_subir(self) -> str:
        return sem_capitulos(self.texto) if self.sobe_sem_eles else self.texto

    def problemas_dos_capitulos(self) -> list[str]:
        confira = [CONFIRA] if self.confira else []
        if self.conserta:
            return [*confira, *A_CONSERTAR]
        motivo = [self.motivo] if self.motivo else []
        problemas = [*confira, *motivo, *avisos_dos_capitulos(self.texto, self.duracao_seg)]
        return [*problemas, SEM_ELES] if self.sobe_sem_eles else problemas

    def problema_do_tamanho(self) -> str:
        sobra = len(self.para_subir.encode()) - LIMITE_DA_DESCRICAO
        if sobra <= 0:
            return ""
        return f"a descrição passa do limite do YouTube em {sobra} (letra com acento conta 2)"


def descricao_do_final(
    meta: MetadadoCorte, corte: Corte, duracao_medida: float | None = None
) -> DescricaoDoFinal:
    """A descrição no tempo do `video.mp4` que vai subir: o registro dele, e a medida do arquivo."""
    texto = meta.descricao_youtube or ""
    escritos = capitulos_da_descricao(texto)
    if not escritos:
        return DescricaoDoFinal(texto, confira=False)
    da_lista = trechos_da_descricao(meta)
    do_final = trechos_do_final(corte)
    # Sem registro do vídeo, a duração do que as linhas seguem ainda diz se ele é o mesmo.
    trechos = do_final or da_lista
    seguem = duracao_de(da_lista)
    if not seguem or problemas_da_lista(escritos, seguem):
        # Julgada como está escrita, no tempo dela: a conta abaixo esconderia o capítulo curto.
        # Consertada, ela seguiria os trechos de agora: se o arquivo já a impede, nem se paga.
        motivo = _o_que_impede(do_final or trechos_de_agora(corte), duracao_medida)
        conserta = not motivo and sem_tempo_confiavel(meta, corte)
        confira = not do_final or not (seguem or conserta)
        duracao = seguem or duracao_medida
        return DescricaoDoFinal(texto, confira, duracao, True, motivo, conserta)
    emenda = _emenda(trechos, duracao_medida)
    presos = prender_a_live(escritos, da_lista, presos_da_descricao(meta))
    no_video = capitulos_mostrados(presos, trechos, emenda or 0.0)
    if trechos == da_lista and not emenda:
        no_video = escritos
    if not no_video or (not do_final and emenda is None):
        return DescricaoDoFinal(texto, True, duracao_medida, sobe_sem_eles=True)
    texto = trocar_capitulos(texto, no_video)
    duracao = duracao_medida or duracao_de(trechos)
    motivo = _o_que_impede(trechos, duracao_medida)
    recusada = bool(avisos_dos_capitulos(texto, duracao))
    return DescricaoDoFinal(texto, not do_final, duracao, bool(motivo) or recusada, motivo)


def _o_que_impede(trechos: Sequence[Trecho], duracao_medida: float | None) -> str:
    """Por que lista nenhuma pode subir com este arquivo; vazio = nada impede, ou não se sabe."""
    if duracao_medida is None:
        return SEM_MEDIDA
    return OUTRA_DURACAO if trechos and _emenda(trechos, duracao_medida) is None else ""


def _emenda(trechos: Sequence[Trecho], duracao_medida: float | None) -> float | None:
    """Quanto cada trecho dura a mais no arquivo; `None` = sem medida, ou é outro vídeo."""
    if duracao_medida is None:
        return None
    sobra = duracao_medida - duracao_de(trechos)
    if not -FOLGA_SEG <= sobra <= FOLGA_SEG + len(trechos) * EMENDA_MAXIMA_SEG:
        return None
    return max(sobra, 0.0) / len(trechos)


def avisos_do_envio(meta: MetadadoCorte, corte: Corte, duracao_medida: float | None) -> list[str]:
    """O que a tela diz antes de publicar, sem bloquear."""
    final = descricao_do_final(meta, corte, duracao_medida)
    capitulos = [f"capítulos: {problema}" for problema in final.problemas_dos_capitulos()]
    tamanho = final.problema_do_tamanho()
    return [*capitulos, tamanho] if tamanho else capitulos
