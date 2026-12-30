"""A agenda do lote, calculada ANTES do clique (D-908).

O operador escolhe os trechos e as redes; esta previsão diz, item a item, em
que dia e hora cada um vai ao ar — e por quê, quando algum fica sem data. A
tela mostra a lista, ele ajusta uma linha se quiser e só então dispara o lote
com a agenda já decidida (`publicacao_lote.criar(agenda=...)`).

O que decide mora no domínio (`escalonamento.escalonar`, e `ritmo_da_fila` quando
a fila passa da meta, RN-84); aqui só se juntam os ingredientes que ele não tem
como buscar: a configuração do canal, o que já está agendado naquela rede e o
relógio. Todo caminho (lotes, YouTube longo, avulso, a frase da tela) passa por
`_planejar`: a conta é uma só.

Vale também para os horizontais (D-934): o lote do YouTube longo pede a agenda
dos cortes no destino `youtube` (`prever_youtube`), e o TikTok horizontal entra
pelo `prever`, com o ritmo e a fila dele, separados dos shorts (RN-29).
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.domain.publicacao.agendamento import HORIZONTE_EM_DIAS
from app.domain.publicacao.escalonamento import (
    FaixaDoPublico,
    ParametrosDoDestino,
    Vaga,
    destino_de,
    escalonar,
    intensidade_em,
)
from app.domain.publicacao.publicacao import Plataforma
from app.domain.publicacao.ritmo_da_fila import (
    FILA_NA_MESMA_CONTA,
    SEM_VIZINHA,
    FilaVizinha,
    SituacaoDaFila,
    cabe_na_meta,
    distribuir_fila_grande,
    frase_da_fila,
    ritmo_normal,
    ritmo_para,
    ritmo_possivel,
)
from app.services import agenda_youtube_em_voo, fila_agendada, registro_do_lote
from app.services.canal import escalonamento_settings

# O formato que o `<input type="datetime-local">` da tela fala, no fuso local.
FORMATO_DA_TELA = "%Y-%m-%dT%H:%M"

# O vídeo horizontal do corte no YouTube. Não é uma `Plataforma` do lote de
# shorts: quem publica é o upload do YouTube; daqui sai só a agenda (D-934).
YOUTUBE_LONGO = "youtube"

# O que saiu há menos de um dia ainda conta: no ritmo de hoje e no intervalo.
PASSADO_QUE_CONTA = timedelta(days=1)


@dataclass(frozen=True)
class LinhaDaAgenda:
    """Um item do lote com a data proposta — ou sem ela, com o motivo."""

    alvo_tipo: str
    alvo_id: str
    plataforma: str
    agendar_para: str
    """`AAAA-MM-DDTHH:MM` local, ou vazio."""
    intensidade: str
    """Força do público na hora proposta (forte/medio/fraco), ou vazio."""
    motivo: str
    """Por que não há data: não coube no horizonte da plataforma."""

    def como_dict(self) -> dict:
        return {
            "alvo_tipo": self.alvo_tipo,
            "alvo_id": self.alvo_id,
            "plataforma": self.plataforma,
            "agendar_para": self.agendar_para,
            "intensidade": self.intensidade,
            "motivo": self.motivo,
        }


async def prever(
    alvos: list[tuple[str, str]],
    plataformas: list[Plataforma],
    *,
    agora: datetime | None = None,
) -> list[LinhaDaAgenda]:
    """A data de cada (alvo, plataforma), na ordem da seleção, rede a rede.

    Cada plataforma é uma fila: parte só do último item dela (RN-29), ou ocupa as
    vagas dos próximos dias quando a fila passa da meta (RN-84).
    """
    agora = agora or datetime.now().astimezone()
    refeitos = {alvo for _, alvo in alvos}
    planos = await _planejar([p.value for p in plataformas], len(alvos), agora, refeitos)
    return [linha for plano in planos for linha in _linhas(alvos, plano)]


async def prever_youtube(
    alvos: list[tuple[str, str]], *, agora: datetime | None = None
) -> list[LinhaDaAgenda]:
    """A data de cada corte no YouTube longo, a partir do último do canal (D-934).

    Com um corte só, é o próximo horário livre da janela: a sugestão do envio
    avulso sai daqui também. Conta também o que um lote ainda está subindo,
    que só chega ao corte quando o upload termina.
    """
    agora = agora or datetime.now().astimezone()
    [plano] = await _planejar([YOUTUBE_LONGO], len(alvos), agora)
    return _linhas(alvos, plano)


@dataclass(frozen=True)
class FilaDoDestino:
    """Como está a fila de uma rede, com a frase que a tela mostra (RN-84)."""

    plataforma: str
    grande: bool
    frase: str


async def descrever_filas(
    plataformas: list[str],
    entrando: int,
    *,
    refeitos: Collection[str] = (),
    agora: datetime | None = None,
) -> list[FilaDoDestino]:
    """A situação de cada fila se `entrando` itens novos forem agendados agora.

    `refeitos` são os vídeos que estão entrando: a vaga antiga deles não conta.
    """
    agora = agora or datetime.now().astimezone()
    filas = []
    planos = await _planejar(plataformas, entrando, agora, refeitos)
    for plano in planos:
        ocupados = await _ocupados(plano.plataforma, plano.ultimo, agora, refeitos)
        a_frente = [m for m in ocupados if m > agora]
        todos = a_frente + plano.horas()
        ate = max(todos).astimezone(agora.tzinfo) if todos else None
        fila = plano.parametros.fila
        normal = ritmo_normal(plano.parametros)
        pedido = ritmo = normal
        if plano.passou_da_meta:
            pedido = plano.ritmo or ritmo_para(len(a_frente), plano.parametros)
        if pedido > normal:
            vizinha = await _vizinha(plano.plataforma, [], agora)
            ritmo = ritmo_possivel(
                pedido, plano.parametros, plano.faixas, agora=agora, vizinha=vizinha
            )
        situacao = SituacaoDaFila(
            na_fila=len(todos),
            ate=ate,
            ritmo=ritmo,
            ritmo_normal=normal,
            meta_dias=fila.meta_dias if fila else None,
            passa_da_meta=not cabe_na_meta(ate, plano.parametros, agora=agora),
            sem_data=entrando - len(plano.horas()),
            horizonte_dias=HORIZONTE_EM_DIAS.get(plano.plataforma),
            sem_espaco=pedido > normal and ritmo == normal,
            so_marcados=entrando == 0,
        )
        filas.append(FilaDoDestino(plano.plataforma, situacao.grande, frase_da_fila(situacao)))
    return filas


@dataclass(frozen=True)
class _Plano:
    """As vagas de UMA rede, e o que se leu para chegar nelas."""

    plataforma: str
    parametros: ParametrosDoDestino
    faixas: tuple[FaixaDoPublico, ...]
    ultimo: datetime | None
    vagas: list[Vaga]
    passou_da_meta: bool
    """No ritmo normal a fila não caberia: as vagas já vêm do ritmo que ela pede."""
    ritmo: int | None = None
    """O ritmo que produziu as vagas da fila grande; `None` no normal ou sem item novo."""

    def horas(self) -> list[datetime]:
        return [vaga.agendamento.quando for vaga in self.vagas if vaga.agendamento]


async def _planejar(
    plataformas: list[str], quantidade: int, agora: datetime, refeitos: Collection[str] = ()
) -> list[_Plano]:
    faixas = tuple(escalonamento_settings.resolver_referencia())
    planos: list[_Plano] = []
    for plataforma in plataformas:
        parametros = escalonamento_settings.resolver_parametros(destino_de(plataforma))
        ultimo = await _ultimo(plataforma)
        horizonte = HORIZONTE_EM_DIAS.get(plataforma)
        vagas = escalonar(
            quantidade, parametros, agora=agora, ultimo=ultimo, horizonte_dias=horizonte
        )
        passou = not _cabe(vagas, ultimo, parametros, agora)
        ocupados: list[datetime] = []
        if passou:
            # O último lido no registro pode ser de um envio dispensado ou refeito, que
            # não ocupa vaga: a fila só é grande se passar da meta também sem eles.
            ocupados = await _ocupados(plataforma, ultimo, agora, refeitos)
            ultimo = max(ocupados, default=None)
            vagas = escalonar(
                quantidade, parametros, agora=agora, ultimo=ultimo, horizonte_dias=horizonte
            )
            passou = not _cabe(vagas, ultimo, parametros, agora)
        ritmo = None
        if passou and quantidade:
            acelerada = distribuir_fila_grande(
                quantidade,
                parametros,
                faixas,
                agora=agora,
                ocupados=ocupados,
                vizinha=await _vizinha(plataforma, planos, agora),
                horizonte_dias=horizonte,
            )
            vagas, ritmo = acelerada.vagas, acelerada.ritmo
        planos.append(_Plano(plataforma, parametros, faixas, ultimo, vagas, passou, ritmo))
    return planos


def _cabe(
    vagas: list[Vaga], ultimo: datetime | None, parametros: ParametrosDoDestino, agora: datetime
) -> bool:
    """No ritmo de sempre, a fila termina dentro da meta? Desligado, cabe."""
    if parametros.fila is None:
        return True
    if not vagas:
        return cabe_na_meta(ultimo, parametros, agora=agora)
    fim = vagas[-1].agendamento
    return fim is not None and cabe_na_meta(fim.quando, parametros, agora=agora)


async def _ultimo(plataforma: str) -> datetime | None:
    if plataforma != YOUTUBE_LONGO:
        return await registro_do_lote.ultimo_agendado([plataforma])
    gravados = await registro_do_lote.ultimo_no_youtube()
    em_voo = agenda_youtube_em_voo.ultima()
    return max(gravados, em_voo) if gravados and em_voo else gravados or em_voo


async def _ocupados(
    plataforma: str, ultimo: datetime | None, agora: datetime, refeitos: Collection[str] = ()
) -> list[datetime]:
    """Os horários da fila de ontem em diante; sem nada depois disso, não há o que ler."""
    desde = agora - PASSADO_QUE_CONTA
    if ultimo is None or ultimo < desde:
        return []
    if plataforma != YOUTUBE_LONGO:
        return await fila_agendada.horarios_marcados(plataforma, desde, refeitos=refeitos)
    gravados = await fila_agendada.horarios_no_youtube(desde)
    em_voo = [quando for quando in agenda_youtube_em_voo.todas() if quando >= desde]
    return gravados + [quando for quando in em_voo if quando not in gravados]


async def _vizinha(plataforma: str, planos: list[_Plano], agora: datetime) -> FilaVizinha:
    """A outra fila da mesma conta: o marcado, e o que esta mesma agenda já propôs para ela."""
    outra = FILA_NA_MESMA_CONTA.get(plataforma)
    if outra is None:
        return SEM_VIZINHA
    marcados = await _ocupados(outra, await _ultimo(outra), agora)
    propostos = [hora for plano in planos if plano.plataforma == outra for hora in plano.horas()]
    parametros = escalonamento_settings.resolver_parametros(destino_de(outra))
    return FilaVizinha(marcados + propostos, parametros)


def _linhas(alvos: list[tuple[str, str]], plano: _Plano) -> list[LinhaDaAgenda]:
    """As linhas de UMA rede: o motor decidiu, aqui só se fala o formato da tela."""
    linhas: list[LinhaDaAgenda] = []
    for (tipo, alvo), vaga in zip(alvos, plano.vagas, strict=True):
        if vaga.agendamento is None:
            linhas.append(LinhaDaAgenda(tipo, alvo, plano.plataforma, "", "", vaga.motivo))
            continue
        quando = vaga.agendamento.quando
        linhas.append(
            LinhaDaAgenda(
                tipo,
                alvo,
                plano.plataforma,
                quando.strftime(FORMATO_DA_TELA),
                intensidade_em(plano.faixas, quando).value,
                "",
            )
        )
    return linhas
