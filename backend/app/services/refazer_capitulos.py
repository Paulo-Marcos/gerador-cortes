"""Os capítulos de uma descrição que já existe, postos no segundo certo (RN-74).

Dois gestos. O conserto roda sozinho, uma vez, ao abrir o corte: os títulos ficam, e a IA só
diz em que ponto da fala cada um começa. O "Refazer capítulos" é do operador e troca a lista.
Nos dois, só as linhas de capítulo mudam.
"""

from __future__ import annotations

import asyncio
from collections.abc import Container, Iterable, Sequence
from dataclasses import dataclass

from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.compartilhado.tempo_da_live import Trecho, instante_na_live, para_bruto
from app.domain.corte.capitulos import (
    DURACAO_MINIMA_SEG,
    Capitulo,
    CapituloNaLive,
    capitulos_da_descricao,
    capitulos_no_video,
    sem_os_curtos,
)
from app.domain.corte.capitulos_por_ponto import (
    CapitulosRecusados,
    Marca,
    conferir,
    ler_capitulos,
    ler_lugares,
    linhas_firmes,
    prender_as_marcas,
)
from app.domain.corte.pontos_da_fala import Ponto
from app.models import Corte, MetadadoCorte, Projeto
from app.services import capitulos_do_corte
from app.services.canal import editorial_skills, ia_por_etapa
from app.services.capitulos_do_roteiro import presos_do_roteiro
from app.services.capitulos_por_ponto import (
    a_consertar,
    linhas_da_fala,
    pedir_capitulos,
    pontos_do_corte,
)
from app.services.claude_ia import SKILL_METADADOS, gerar_json
from app.services.creditos_da_descricao import montar_creditos
from app.services.metadados_em_geracao import reservar, reservar_ou_recusar
from app.services.regioes_do_bruto import trechos_de_hoje
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

_em_curso: dict[str, asyncio.Task[bool]] = {}
_SEM_FALA = "A fala deste corte não tem tempo para achar os capítulos. Sincronize o corte antes."


@dataclass(frozen=True)
class _Lido:
    corte: Corte
    projeto: Projeto
    linhas: list[Capitulo]
    # De que trechos é o vídeo em cujo tempo as linhas estão; vazio = não se sabe.
    em_que_tempo: list[Trecho]
    a_consertar: bool
    pontos: list[Ponto]
    trechos: list[Trecho]

    @property
    def fim(self) -> float:
        return sum(fim - inicio for inicio, fim in self.trechos)


async def consertar(corte_id: str) -> bool:
    """Acerta o tempo da lista torta ou sem registro, e diz se acertou.

    A que já serve não é tocada. A que a IA não acertou não é paga outra vez. Quem chega com ele
    em curso (o corte reaberto, o envio) recebe o mesmo resultado, até quando a IA cai.
    """
    if corte_id not in _em_curso:
        tarefa = asyncio.create_task(_consertar(corte_id))
        _em_curso[corte_id] = tarefa
        tarefa.add_done_callback(lambda _fim: _em_curso.pop(corte_id, None))
    # Quem desiste de esperar não derruba o conserto dos outros.
    return await asyncio.shield(_em_curso[corte_id])


async def _consertar(corte_id: str) -> bool:
    reserva = reservar(corte_id)
    if reserva is None:
        # Um Regerar ou um Refazer está trocando a lista: não há o que consertar nesta.
        return False
    with reserva:
        lido = await _ler(corte_id)
        if not lido.a_consertar:
            return False
        try:
            presos = await _nos_lugares_certos(lido)
            return await _gravar(lido, presos, conserto=True)
        except (CapitulosRecusados, ValueError) as recusa:
            # `ValueError` é a resposta que não dá para ler: foi paga, e não se repete sozinha.
            # A IA que nem respondeu levanta outro erro, e fica para a próxima vez.
            async with AsyncSessionLocal() as db:
                await capitulos_do_corte.anotar_a_recusa(
                    db, await _metadado(db, corte_id), lido.linhas, str(recusa)
                )
                await db.commit()
            return False


@ia_por_etapa.com_troca(ia_por_etapa.Etapa.METADADOS)
async def refazer(corte_id: str, provider: ProviderIA) -> None:
    """Troca a lista por uma nova; se a nova não serve, a de antes fica e o motivo sobe."""
    with reservar_ou_recusar(corte_id):
        lido = await _ler(corte_id)
        presos = await presos_do_roteiro(lido.corte, lido.projeto)
        if not presos:
            skill = editorial_skills.resolver_skill(SKILL_METADADOS)
            chapters = await pedir_capitulos(lido.pontos, provider, skill, corte_id)
            marcas = ler_capitulos(chapters, lido.pontos, lido.fim)
            if not marcas:
                raise PedidoInvalido("A IA não viu etapas claras para dividir este corte.")
            presos = prender_as_marcas(marcas, lido.trechos)
        if not await _gravar(lido, presos, conserto=False):
            raise PedidoInvalido("A descrição mudou enquanto a IA pensava. Peça de novo.")


async def _nos_lugares_certos(lido: _Lido) -> list[CapituloNaLive]:
    do_roteiro = await presos_do_roteiro(lido.corte, lido.projeto)
    # Só as que estão no corte: o roteiro é do vídeo montado inteiro.
    perguntas = [c.titulo for c in capitulos_no_video(do_roteiro, lido.trechos)]
    if do_roteiro and perguntas == [c.titulo for c in lido.linhas]:
        return do_roteiro
    firmes = _as_que_ja_servem(lido)
    lugares = await _perguntar_os_lugares(lido)
    # Perto demais de uma linha que já serve, quem cede é a outra.
    longe = {i: seg for i, seg in lugares.items() if _longe(seg, firmes.values())}
    onde = longe | firmes
    # Tirar um capítulo é do operador: ou todos têm lugar, ou a lista fica como está.
    _exigir_todas(lido.linhas, onde, "ficou sem um lugar certo na fala")
    marcas = [Marca(onde[i], linha.titulo) for i, linha in enumerate(lido.linhas)]
    ficam = conferir(marcas, lido.fim)
    com_tempo = sem_os_curtos([marca.inicio_seg for marca in marcas], lido.fim)
    _exigir_todas(lido.linhas, com_tempo, f"ficaria com menos de {DURACAO_MINIMA_SEG} segundos")
    return prender_as_marcas(ficam, lido.trechos)


def _exigir_todas(linhas: Sequence[Capitulo], ficam: Container[int], falta: str) -> None:
    for i, linha in enumerate(linhas):
        if i not in ficam:
            raise CapitulosRecusados(f'"{linha.titulo}" {falta}')


def _as_que_ja_servem(lido: _Lido) -> dict[int, float]:
    """As linhas boas da lista torta, no tempo da fala de agora; sem registro, nenhuma.

    O corte pode ter mudado depois do bruto em cujo tempo elas estão: passam pela live.
    """
    duracao = sum(fim - inicio for inicio, fim in lido.em_que_tempo)
    servem: dict[int, float] = {}
    for i in linhas_firmes(lido.linhas, duracao):
        instante = instante_na_live(lido.linhas[i].inicio_seg, lido.em_que_tempo)
        if instante is None:
            continue
        agora = para_bruto([(instante, instante + 1)], lido.trechos)
        if agora:
            servem[i] = agora[0][0]
    return servem


def _longe(inicio: float, ancoras: Iterable[float]) -> bool:
    return all(abs(inicio - ancora) >= DURACAO_MINIMA_SEG for ancora in ancoras)


async def _perguntar_os_lugares(lido: _Lido) -> dict[int, float]:
    titulos = "\n".join(f"{n}. {linha.titulo}" for n, linha in enumerate(lido.linhas, 1))
    prompt = (
        "Os capítulos deste vídeo já têm título, mas o lugar deles se perdeu. Diga em que ponto "
        "da fala cada um começa.\n\n"
        f"=== CAPÍTULOS, NA ORDEM DO VÍDEO ===\n{titulos}\n\n"
        "=== FALA DO VÍDEO, EM PONTOS NUMERADOS: [número] (tempo) fala ===\n"
        f"{linhas_da_fala(lido.pontos)}\n\n"
        "- Escolha o ponto em que a fala sobre o assunto começa. Não escreva horário nem mude "
        "título.\n"
        f"- Os números sobem na ordem da lista, de {lido.pontos[0].numero} a "
        f"{lido.pontos[-1].numero}. O capítulo sem fala que combine com ele leva `null`.\n\n"
        'Responda só com este JSON: {"capitulos": [{"capitulo": 1, "ponto": 1}, '
        '{"capitulo": 2, "ponto": 14}]}'
    )
    skill = editorial_skills.resolver_skill(SKILL_METADADOS)
    resposta, _ = await ia_por_etapa.atender(
        ia_por_etapa.Etapa.METADADOS,
        None,
        lambda ia: gerar_json(ia, prompt, skill, SKILL_METADADOS, corte_id=lido.corte.id),
    )
    return ler_lugares(resposta, len(lido.linhas), lido.pontos)


async def _gravar(lido: _Lido, presos: Sequence[CapituloNaLive], *, conserto: bool) -> bool:
    async with AsyncSessionLocal() as db:
        corte = await db.get(Corte, lido.corte.id)
        if corte is None:
            raise NaoEncontrado("Corte não encontrado")
        meta = await _metadado(db, corte.id)
        creditos = montar_creditos(lido.projeto, corte, meta.link_live_com_timestamp, "", "", "")
        gravou = await capitulos_do_corte.gravar_os_refeitos(
            db,
            corte,
            meta,
            lido.linhas,
            capitulos_do_corte.Refeitos(presos, lido.trechos, creditos, conserto),
        )
        await db.commit()
    return gravou


async def _ler(corte_id: str) -> _Lido:
    async with AsyncSessionLocal() as db:
        corte = await db.get(Corte, corte_id)
        projeto = await db.get(Projeto, corte.projeto_id) if corte else None
        if corte is None or projeto is None:
            raise NaoEncontrado("Corte não encontrado")
        meta = await _metadado(db, corte_id)
    pontos = pontos_do_corte(corte)
    if not pontos:
        raise PedidoInvalido(_SEM_FALA)
    return _Lido(
        corte=corte,
        projeto=projeto,
        linhas=capitulos_da_descricao(meta.descricao_youtube or ""),
        em_que_tempo=capitulos_do_corte.trechos_da_descricao(meta),
        a_consertar=a_consertar(meta, corte),
        pontos=pontos,
        trechos=trechos_de_hoje(corte),
    )


async def _metadado(db: AsyncSession, corte_id: str) -> MetadadoCorte:
    meta = await db.scalar(select(MetadadoCorte).where(MetadadoCorte.corte_id == corte_id))
    if meta is None or not (meta.descricao_youtube or "").strip():
        raise NaoEncontrado("Este corte ainda não tem descrição. Gere os metadados antes.")
    return meta
