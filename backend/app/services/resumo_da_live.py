"""RN-93: a IA escolhe os melhores momentos da live, e o roteiro entra pronto na montagem.

O resumo mora num tema só dele, com passagens e montagem iguais às que o operador faz à mão:
por isso a cópia do tempo da live e a proteção do vídeo em uso valem sem regra nova. Cada
pedido cria outro tema, e nenhum mexe no que já existe.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Sequence
from typing import TypeVar

from app.config import settings
from app.database import AsyncSessionLocal
from app.domain.compartilhado.fala_da_live import Fala
from app.domain.compartilhado.ia_por_etapa import Etapa
from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.compartilhado.time_convert import seg_to_duracao_humana
from app.domain.passagem import resumo_da_live as dominio
from app.domain.passagem.montagem import Escolha, itens_para_json, montar_itens
from app.domain.passagem.passagem_guardada import chave_do_tema, intervalo_da_passagem
from app.domain.passagem.resumo_da_live import DuracaoAlvo, Momento, RespostaRecusada
from app.models import Montagem, PassagemGuardada, Tema
from app.services.canal import editorial_scaffolds, editorial_skills, ia_por_etapa
from app.services.ciclo_de_vida import exigir_a_live
from app.services.claude_ia import gerar_json, registrar_skill_usada
from app.services.live_do_resumo import LiveDoResumo
from app.services.montagens import item_da_passagem
from app.services.passagens import copiar_da_live
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

SKILL_RESUMO = "resumo-da-live-expert"
_SCAFFOLD = "resumo-da-live"
T = TypeVar("T")


async def gerar(live: LiveDoResumo, alvo: DuracaoAlvo) -> str:
    """Gera e grava o roteiro; devolve o tema em que ele ficou."""

    async def com(ia: ProviderIA) -> list[Momento]:
        return await _escolher(live, alvo, ia)

    momentos, _ = await ia_por_etapa.atender(Etapa.RESUMO_DA_LIVE, None, com)
    return await _gravar(live, momentos)


async def _escolher(live: LiveDoResumo, alvo: DuracaoAlvo, ia: ProviderIA) -> list[Momento]:
    limite = settings.claude_analise_max_chars_direto
    falas, parte = live.falas, ""
    partes = dominio.repartir(falas, limite)
    if len(partes) > 1:
        # Não cabe numa chamada: cada parte indica os seus candidatos, e a última monta.
        falas = []
        for i, da_parte in enumerate(partes, start=1):
            aviso = (
                f"Esta é a parte {i} de {len(partes)} da live. Indique só os melhores momentos "
                "dela: outra chamada escolhe entre os das partes todas. Se não houver nenhum, "
                "ou menos do que a duração pede, devolva só o que vale.\n\n"
            )
            falas += await _perguntar(live, alvo, ia, da_parte, aviso, dominio.ler_candidatas)
        parte = (
            "Estes são os momentos já separados de uma live longa. Monte o roteiro com eles.\n\n"
        )
        if not falas or len(dominio.repartir(falas, limite)) > 1:
            raise RespostaRecusada("A IA não conseguiu separar os melhores momentos desta live.")
    return await _perguntar(
        live, alvo, ia, falas, parte, lambda r, f: dominio.ler_roteiro(r, f, alvo)
    )


async def _perguntar(
    live: LiveDoResumo,
    alvo: DuracaoAlvo,
    ia: ProviderIA,
    falas: Sequence[Fala],
    parte: str,
    ler: Callable[[dict, Sequence[Fala]], T],
) -> T:
    """Uma chamada; a resposta que não serve volta à IA uma vez, com o que está errado."""
    skill = editorial_skills.resolver_skill(SKILL_RESUMO)
    scaffold = editorial_scaffolds.resolver_scaffold(_SCAFFOLD)
    registrar_skill_usada(SKILL_RESUMO, skill, scaffold)

    async def pedir(correcao: str) -> T:
        prompt = scaffold.format(
            titulo_live=live.titulo,
            duracao_humana=seg_to_duracao_humana(live.duracao_seg),
            sinais=live.sinais,
            parte=parte,
            texto_das_falas=dominio.texto_das_falas(falas),
            duracao_min=alvo.min_min,
            duracao_max=alvo.max_min,
            ultima_fala=falas[-1].numero,
            correcao=correcao,
        )
        resposta = await gerar_json(ia, prompt, skill, SKILL_RESUMO, projeto_id=live.projeto_id)
        return ler(resposta, falas)

    try:
        return await pedir("")
    except RespostaRecusada as recusa:
        logger.warning("[Resumo] %s na live %s: %s", ia, live.projeto_id[:8], recusa)
        return await pedir(
            f"\nA sua resposta anterior foi recusada. {recusa} Corrija isso e confira o resto.\n"
        )


async def _gravar(live: LiveDoResumo, momentos: Sequence[Momento]) -> str:
    """Tema, passagens e montagem de uma vez: ou o roteiro inteiro, ou nada."""
    async with AsyncSessionLocal() as db, db.begin():
        tema_id = await _criar_tema(db, live)
        projeto = await exigir_a_live(db, live.projeto_id)
        passagens: list[PassagemGuardada] = []
        for momento in momentos:
            intervalo = intervalo_da_passagem(
                momento.inicio_seg,
                momento.fim_seg,
                corte=None,
                duracao_da_live_seg=live.duracao_seg,
            )
            copia = copiar_da_live(projeto, live.transcricao, intervalo)
            passagens.append(PassagemGuardada(id=str(uuid.uuid4()), tema_id=tema_id, **copia))
        db.add_all(passagens)
        escolhas = [
            Escolha(passagem.id, momento.pergunta, momento.papel)
            for passagem, momento in zip(passagens, momentos, strict=True)
        ]
        itens = montar_itens(escolhas, {p.id: item_da_passagem(p) for p in passagens})
        db.add(
            Montagem(
                id=str(uuid.uuid4()),
                tema_id=tema_id,
                itens=itens_para_json(itens),
                resumo_da_live=live.video_id,
            )
        )
    return tema_id


async def _criar_tema(db: AsyncSession, live: LiveDoResumo) -> str:
    """Um tema novo, com o primeiro nome livre."""
    tema_id = str(uuid.uuid4())
    nomes = dominio.nomes_do_tema(live.titulo, live.data)
    criado = None
    while criado is None:
        nome = next(nomes)
        criado = await db.scalar(
            insert(Tema)
            .values(id=tema_id, nome=nome, chave=chave_do_tema(nome))
            .on_conflict_do_nothing(index_elements=[Tema.chave])
            .returning(Tema.id)
        )
    return tema_id
