"""RN-75: separa a live em assuntos, com uma chamada de IA, e guarda o mapa.

Chamado pela cadeia da análise (RN-61), no fim, e pelo pedido do editor
(`pedido_dos_assuntos`). O mapa que já existe nunca é refeito aqui.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass

from app.config import settings
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido, ServicoExternoFalhou
from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.compartilhado.time_convert import seg_to_duracao_humana
from app.domain.passagem.passagem_guardada import chave_do_tema
from app.domain.projeto import assuntos_da_live as dominio
from app.domain.projeto import cadeia_da_analise as dominio_da_cadeia
from app.domain.projeto.assuntos_da_live import Assunto, Bloco, Comeco
from app.domain.projeto.cadeia_da_analise import NOME_DA_IA
from app.domain.projeto.transcricao_utils import motivo_transcricao_inutilizavel
from app.models import AssuntoDaLive, Montagem, Projeto, Tema
from app.services.canal import editorial_scaffolds, editorial_skills
from app.services.ciclo_de_vida import exigir_a_live, live_a_analisar
from app.services.claude_ia import gerar_json, registrar_skill_usada
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

SKILL_ASSUNTOS = "assuntos-expert"
_SCAFFOLD = "assuntos"
ORIGEM_SEM_FALA = "sem_fala"


@dataclass(frozen=True)
class _Live:
    """O que a geração lê antes de soltar o banco: a IA leva minutos (ADR-0016)."""

    projeto_id: str
    titulo: str
    duracao_seg: int
    blocos: list[Bloco]
    temas: list[str]


async def tem_mapa(db: AsyncSession, projeto_id: str) -> bool:
    return bool(await db.scalar(select(exists().where(AssuntoDaLive.projeto_id == projeto_id))))


async def gerar(projeto_id: str, ias: Sequence[ProviderIA]) -> None:
    """Gera o mapa com a primeira IA que responder direito; as que falham vão no motivo."""
    async with AsyncSessionLocal() as db:
        live = None if await tem_mapa(db, projeto_id) else await _ler_a_live(db, projeto_id)
    if live is None:
        await _dar_baixa(projeto_id)
        return
    falhas: dict[ProviderIA, str] = {}
    for ia in ias:
        try:
            mapa = await _separar(live, ia)
        except Exception as erro:  # noqa: BLE001 — a que falha dá lugar à outra
            logger.warning("[Assuntos] %s falhou na live %s: %s", ia, projeto_id[:8], erro)
            falhas[ia] = str(erro) or type(erro).__name__
            continue
        await _gravar(live, mapa, ia)
        return
    raise ServicoExternoFalhou(_motivo(falhas))


def _motivo(falhas: dict[ProviderIA, str]) -> str:
    if not falhas:
        return "As duas IAs falharam na análise desta live, e o mapa de assuntos não foi pedido."
    return " ".join(f"{NOME_DA_IA[ia]}: {motivo}" for ia, motivo in falhas.items())


async def _ler_a_live(db: AsyncSession, projeto_id: str) -> _Live:
    projeto = await live_a_analisar(db, projeto_id)
    if projeto is None:
        raise NaoEncontrado("Projeto não encontrado")
    transcricao = exigir_transcricao(projeto)
    # O tema de um resumo é de uma live só (RN-93): não serve de sugestão para outra.
    de_resumo = select(Montagem.tema_id).where(Montagem.resumo_da_live.is_not(None))
    temas = await db.scalars(
        select(Tema.nome).where(Tema.id.not_in(de_resumo)).order_by(Tema.chave)
    )
    return _Live(
        projeto_id,
        projeto.titulo_live or "",
        projeto.duracao_segundos or 0,
        dominio.agrupar_em_blocos(transcricao),
        list(temas),
    )


def exigir_transcricao(projeto: Projeto) -> list[dict]:
    """A transcrição com fala, ou o motivo, antes de pagar por uma chamada (D-445)."""
    try:
        transcricao = json.loads(projeto.transcricao_raw or "[]")
    except ValueError:
        transcricao = []
    segmentos = transcricao if isinstance(transcricao, list) else []
    motivo = motivo_transcricao_inutilizavel(
        segmentos, duracao_video_seg=projeto.duracao_segundos or 0
    )
    if motivo:
        raise PedidoInvalido(motivo)
    if not dominio.agrupar_em_blocos(segmentos):
        raise PedidoInvalido("A transcrição desta live não tem fala, só marcas de som.")
    return segmentos


async def _separar(live: _Live, ia: ProviderIA) -> list[Assunto]:
    skill = editorial_skills.resolver_skill(SKILL_ASSUNTOS)
    scaffold = editorial_scaffolds.resolver_scaffold(_SCAFFOLD)
    registrar_skill_usada(SKILL_ASSUNTOS, skill, scaffold)
    partes = dominio.repartir(live.blocos, settings.claude_analise_max_chars_direto)
    comecos: list[Comeco] = []
    for indice, parte in enumerate(partes):
        prompt = scaffold.format(
            titulo_live=live.titulo,
            duracao_humana=seg_to_duracao_humana(live.duracao_seg),
            temas_do_canal="\n".join(f"- {tema}" for tema in live.temas) or "(nenhum ainda)",
            parte=_aviso_da_parte(indice, len(partes), comecos),
            texto_transcricao="\n".join(bloco.linha for bloco in parte),
            primeiro_bloco=parte[0].numero,
            ultimo_bloco=parte[-1].numero,
        )
        resposta = await gerar_json(ia, prompt, skill, SKILL_ASSUNTOS, projeto_id=live.projeto_id)
        comecos += dominio.ler_resposta(resposta, parte, ha_anterior=bool(comecos))
    return dominio.montar_o_mapa(comecos, live.blocos, live.duracao_seg)


def _aviso_da_parte(indice: int, total: int, comecos: Sequence[Comeco]) -> str:
    """Na live que não cabe numa chamada, a parte seguinte sabe onde a anterior parou."""
    if not comecos:
        return "" if total == 1 else f"Esta é a parte 1 de {total} da live.\n\n"
    ultimo = comecos[-1]
    return (
        f"Esta é a parte {indice + 1} de {total} da live. A anterior terminou neste assunto: "
        f'"{ultimo.titulo}" ({ultimo.resumo}). Se esta parte começa ainda nele, responda '
        '"continua_o_anterior": true e liste só os assuntos que começam depois.\n\n'
    )


async def _gravar(live: _Live, mapa: list[Assunto], ia: ProviderIA) -> None:
    nomes = {chave_do_tema(tema): tema for tema in live.temas}
    async with AsyncSessionLocal() as db:
        for assunto in mapa:
            tema = nomes.get(chave_do_tema(assunto.tema), assunto.tema)
            db.add(_linha(live.projeto_id, assunto, tema, ia))
        # Removida enquanto a IA respondia, a live deixaria o mapa sem dono.
        projeto = await exigir_a_live(db, live.projeto_id)
        _dar_baixa_no(projeto)
        await db.commit()


def _linha(projeto_id: str, assunto: Assunto, tema: str, ia: ProviderIA) -> AssuntoDaLive:
    return AssuntoDaLive(
        id=str(uuid.uuid4()),
        projeto_id=projeto_id,
        inicio_seg=assunto.inicio_seg,
        fim_seg=assunto.fim_seg,
        titulo=assunto.titulo,
        resumo=assunto.resumo,
        tema_sugerido=tema,
        origem=ORIGEM_SEM_FALA if assunto.sem_fala else ia,
        proposta=json.dumps(asdict(assunto), ensure_ascii=False),
    )


async def _dar_baixa(projeto_id: str) -> None:
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await db.get(Projeto, projeto_id)
        if projeto is not None:
            _dar_baixa_no(projeto)


def _dar_baixa_no(projeto: Projeto) -> None:
    """O mapa saiu, pela cadeia ou pelo editor: o "Repetir o que faltou" não o cobra mais."""
    cadeia = dominio_da_cadeia.ler(projeto.cadeia_da_analise)
    if cadeia is not None and cadeia.faltam_assuntos:
        cadeia.concluir_assuntos()
        projeto.cadeia_da_analise = dominio_da_cadeia.gravar(cadeia)
