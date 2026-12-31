"""D-447: avaliação automática do bruto — montagem do material e persistência.

Divisão de trabalho: aqui mora tudo que toca banco (montar o contexto a partir do
corte, gravar o parecer, ler o histórico); o vocabulário e a validação vivem no
domínio puro (`app.domain.corte.avaliacao_bruto`); a chamada ao Claude vive em
`claude_ia`, junto com as demais etapas editoriais — mesmo arranjo de
`metadados` e `avaliacao_thumbnail`.

Uma linha por GERAÇÃO de bruto, nunca sobrescrita: a série é o produto. É ela
que responde "os cortes desta live ficaram melhores que os da anterior?" e que
alimenta o refino da skill que propõe os cortes.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.database import AsyncSessionLocal
from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.compartilhado.tempo_da_live import Trecho, mesmos_trechos
from app.domain.compartilhado.time_convert import seg_to_hms_short
from app.domain.corte.arranjo_blocos import parse as parse_arranjo
from app.domain.corte.arranjo_blocos import reconciliar, segmentos_na_ordem
from app.domain.corte.avaliacao_bruto import (
    AvaliacaoNormalizada,
    Emenda,
    calcular_emendas,
    montar_texto_avaliado,
    normalizar_avaliacao,
    rotulo_do_tipo,
    tipos_disponiveis,
    trecho_seguinte,
)
from app.domain.corte.metadado_corte import titulo_do_corte
from app.domain.corte.motivos_na_live import ligar_a_live
from app.domain.corte.motivos_no_bruto import ligar_ao_bruto
from app.domain.corte.segment_calculator import normalizar_desvio
from app.infrastructure import trechos_do_bruto
from app.models import AvaliacaoBruto, Corte, Projeto
from app.services.canal import editorial_scaffolds, editorial_skills, ia_por_etapa
from app.services.claude_ia import gerar_json, modelo_usado, registrar_skill_usada, sha1_curto
from app.services.fala_do_bruto import bruto_em_disco
from app.services.video_da_pos import video_da_nota
from sqlalchemy import func, select

logger = logging.getLogger(__name__)

# A skill que avalia a estrutura do bruto — a avaliação pela IA mora aqui (D-704).
_SKILL_AVALIACAO = "avaliador-bruto"

# A mais nova é a que leu o corte por último, e não a que a IA respondeu por último. Nota de
# antes da D-1344 não tem o `lido_em`.
_DA_MAIS_NOVA = (
    func.coalesce(AvaliacaoBruto.lido_em, AvaliacaoBruto.criado_em).desc(),
    AvaliacaoBruto.criado_em.desc(),
)


def _agora() -> datetime:
    """Em UTC sem fuso, como o banco guarda."""
    return datetime.now(UTC).replace(tzinfo=None)


@dataclass(frozen=True)
class ContextoAvaliacao:
    """O material do prompt + os números que descrevem a geração avaliada."""

    corte_id: str
    projeto_id: str
    titulo: str
    tema_central: str
    duracao_seg: float
    emendas: list[Emenda]
    texto_avaliado: str
    # De onde na live saiu o texto, na ordem em que toca (RN-80).
    trechos: list[Trecho] = field(default_factory=list)
    lido_em: datetime = field(default_factory=_agora)

    @property
    def total_emendas(self) -> int:
        return len(self.emendas)

    @property
    def removido_seg(self) -> float:
        return round(sum(e.removido_seg for e in self.emendas), 2)


async def montar_contexto(corte_id: str) -> ContextoAvaliacao:
    """Reúne o que o avaliador precisa ver: o bruto com as emendas marcadas.

    Levanta `LookupError` quando o corte não existe e `ValueError` quando não há
    transcrição final — sem ela não há o que avaliar, e mandar um prompt vazio
    para a IA só produziria um parecer inventado.
    """
    lido_em = _agora()
    async with AsyncSessionLocal() as db:
        corte = await db.get(Corte, corte_id)
        if not corte:
            raise LookupError(f"Corte {corte_id!r} não encontrado")

        transcricao = _json_lista(corte.transcricao_final)
        if not transcricao:
            raise ValueError("O corte não tem transcrição final — gere o bruto antes de avaliá-lo.")

        desvios = [normalizar_desvio(d) for d in _json_lista(corte.desvios)]
        inicio = float(corte.inicio_seg or 0.0)
        fim = float(corte.fim_seg or 0.0)
        # D-576: as emendas são as do bruto REAL, que segue o arranjo de blocos.
        # Calculá-las em ordem cronológica descreveria um vídeo que não existe —
        # e é justamente na emenda que o avaliador julga se o corte se sustenta.
        arranjo = reconciliar(parse_arranjo(corte.arranjo_blocos), inicio, fim)
        segmentos = segmentos_na_ordem(arranjo, inicio, fim, desvios)
        emendas = calcular_emendas(segmentos, desvios)
        duracao = float(corte.duracao_clip_seg or 0.0) or sum(
            float(s["end"]) - float(s["start"]) for s in segmentos
        )
        # D-996: o fim do bruto é o do último segmento exibido (o corte pode
        # terminar num desvio, ou num bloco que o arranjo pôs por último).
        projeto = await db.get(Projeto, corte.projeto_id)
        seguinte = trecho_seguinte(
            _json_lista(projeto.transcricao_raw if projeto else None),
            float(segmentos[-1]["end"]) if segmentos else fim,
        )

        return ContextoAvaliacao(
            corte_id=corte.id,
            projeto_id=corte.projeto_id,
            titulo=titulo_do_corte(corte),
            tema_central=corte.tema_central or "",
            duracao_seg=round(duracao, 2),
            emendas=emendas,
            texto_avaliado=montar_texto_avaliado(transcricao, emendas, seguinte),
            trechos=[(round(float(s["start"]), 3), round(float(s["end"]), 3)) for s in segmentos],
            lido_em=lido_em,
        )


async def registrar_avaliacao(
    contexto: ContextoAvaliacao,
    avaliacao: AvaliacaoNormalizada,
    *,
    modelo: str = "",
    skill_sha: str = "",
) -> dict:
    """Grava mais uma linha na série de avaliações do corte e a devolve serializada."""
    registro = AvaliacaoBruto(
        id=str(uuid.uuid4()),
        corte_id=contexto.corte_id,
        projeto_id=contexto.projeto_id,
        nota=avaliacao.nota,
        veredito=avaliacao.veredito,
        parecer=avaliacao.parecer,
        apontamentos=json.dumps(avaliacao.apontamentos, ensure_ascii=False),
        duracao_seg=contexto.duracao_seg,
        total_emendas=contexto.total_emendas,
        removido_seg=contexto.removido_seg,
        trechos=json.dumps(contexto.trechos),
        lido_em=contexto.lido_em,
        modelo=modelo,
        skill_sha=skill_sha,
    )
    async with AsyncSessionLocal() as db:
        db.add(registro)
        await db.commit()
        corte = await db.get(Corte, contexto.corte_id)
    logger.info(
        "[AvaliacaoBruto] corte=%s nota=%s veredito=%s apontamentos=%d",
        contexto.corte_id[:8],
        avaliacao.nota,
        avaliacao.veredito,
        len(avaliacao.apontamentos),
    )
    return _da_ultima(registro, corte)


@ia_por_etapa.com_troca(ia_por_etapa.Etapa.AVALIACAO_DO_BRUTO)
async def avaliar_bruto_via_claude(corte_id: str, provider: ProviderIA) -> dict:
    """Avalia a ESTRUTURA do bruto recém-gerado e registra o parecer (D-447).

    Roda depois da geração do bruto, sobre a transcrição que sobrou com as
    emendas marcadas — o único material em que os defeitos de costura são
    visíveis. Persiste uma linha na série de avaliações do corte.

    Levanta `LookupError` (corte inexistente) ou `ValueError` (sem
    transcrição final, ou retorno do modelo sem nota utilizável). Quem chama
    no fluxo automático trata a falha como não-fatal: a avaliação é
    observação sobre o bruto, não parte da entrega dele.
    """
    contexto = await montar_contexto(corte_id)

    skill = editorial_skills.resolver_skill(_SKILL_AVALIACAO)
    scaffold = editorial_scaffolds.resolver_scaffold("avaliacao-bruto")
    prompt = scaffold.format(
        titulo=contexto.titulo,
        tema_central=contexto.tema_central,
        duracao_humana=seg_to_hms_short(contexto.duracao_seg),
        total_emendas=contexto.total_emendas,
        removido_humano=seg_to_hms_short(contexto.removido_seg),
        tipos_apontamento="\n".join(
            f"- {tipo['slug']}: {tipo['rotulo']}" for tipo in tipos_disponiveis()
        ),
        texto_avaliado=contexto.texto_avaliado,
    )
    registrar_skill_usada(_SKILL_AVALIACAO, skill, scaffold)
    resultado = await gerar_json(
        provider,
        prompt,
        skill,
        _SKILL_AVALIACAO,
        projeto_id=contexto.projeto_id,
        corte_id=corte_id,
    )
    return await registrar_avaliacao(
        contexto,
        normalizar_avaliacao(resultado),
        modelo=modelo_usado(skill, provider),
        skill_sha=sha1_curto(skill.corpo),
    )


async def ultima_avaliacao(corte_id: str) -> dict | None:
    """A avaliação mais recente do corte — `None` quando nunca foi avaliado."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(AvaliacaoBruto)
            .where(AvaliacaoBruto.corte_id == corte_id)
            .order_by(*_DA_MAIS_NOVA)
            .limit(1)
        )
        registro = result.scalar_one_or_none()
        if registro is None:
            return None
        corte = await db.get(Corte, corte_id)
        return _da_ultima(registro, corte)


async def historico(corte_id: str) -> list[dict]:
    """Todas as avaliações do corte, da mais recente para a mais antiga."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(AvaliacaoBruto)
            .where(AvaliacaoBruto.corte_id == corte_id)
            .order_by(*_DA_MAIS_NOVA)
        )
        return [_serializar(r) for r in result.scalars().all()]


async def avaliacoes_do_projeto(projeto_id: str) -> list[dict]:
    """A avaliação mais recente de CADA corte da live — a visão de levantamento.

    Uma linha por corte (a última), porque a pergunta desta tela é "como está
    esta live", não "como cada corte evoluiu" — essa é a de `historico`.
    """
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(AvaliacaoBruto)
            .where(AvaliacaoBruto.projeto_id == projeto_id)
            .order_by(*_DA_MAIS_NOVA)
        )
        vistos: set[str] = set()
        recentes: list[dict] = []
        for registro in result.scalars().all():
            if registro.corte_id in vistos:
                continue
            vistos.add(registro.corte_id)
            recentes.append(_serializar(registro))
    return recentes


def _do_bruto_atual(corte: Corte | None, registro: AvaliacaoBruto) -> bool:
    """`False` só quando o bruto em disco foi cortado depois da leitura desta nota."""
    bruto = bruto_em_disco(corte.arquivo_clip_path, corte.projeto_id) if corte else None
    cortado_em = trechos_do_bruto.gravado_em(bruto) if bruto else None
    return cortado_em is None or cortado_em <= (registro.lido_em or registro.criado_em)


def _da_ultima(registro: AvaliacaoBruto, corte: Corte | None) -> dict:
    """A última nota do corte, a que a tela mostra: diz também do vídeo que a Pós toca."""
    nota = _serializar(registro)
    da_nota = _json_lista(registro.trechos)
    video = video_da_nota(corte, da_nota) if corte else None
    return {
        **nota,
        "do_bruto_atual": _do_bruto_atual(corte, registro),
        "apontamentos": ligar_ao_bruto(
            nota["apontamentos"], da_nota, video.trechos if video else None
        ),
        "video_na_pos": video.fonte if video else None,
        "mesmos_trechos": mesmos_trechos(video.trechos, da_nota) if video else None,
    }


def _json_lista(bruto: str | None) -> list:
    """Parse tolerante de coluna JSON: dado corrompido vira lista vazia."""
    try:
        dados = json.loads(bruto or "[]")
    except (ValueError, TypeError):
        return []
    return dados if isinstance(dados, list) else []


def _serializar(registro: AvaliacaoBruto) -> dict:
    apontamentos = ligar_a_live(_json_lista(registro.apontamentos), _json_lista(registro.trechos))
    return {
        "id": registro.id,
        "corte_id": registro.corte_id,
        "projeto_id": registro.projeto_id,
        "nota": registro.nota,
        "veredito": registro.veredito,
        "parecer": registro.parecer or "",
        # `rotulo` sai pronto para a UI não duplicar o vocabulário do domínio.
        "apontamentos": [
            {**a, "rotulo": rotulo_do_tipo(str(a.get("tipo", "")))} for a in apontamentos
        ],
        "duracao_seg": registro.duracao_seg,
        "duracao_hms": seg_to_hms_short(registro.duracao_seg or 0.0),
        "total_emendas": registro.total_emendas,
        "removido_seg": registro.removido_seg,
        "modelo": registro.modelo or "",
        "criado_em": registro.criado_em.isoformat() if registro.criado_em else None,
    }
