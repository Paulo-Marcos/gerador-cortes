"""D-305: sincroniza as estatísticas do YouTube dos vídeos do canal e as cruza
com os cortes locais.

Orquestra a infra (`infrastructure/youtube_analytics.py`, chamadas OAuth
bloqueantes rodadas em thread) e o domínio puro (`domain/publicacao/youtube_stats.py`,
agregações). Responsabilidades:

- **sync** (idempotente, upsert por `video_id`): lista uploads do canal + puxa
  métricas lifetime e grava/atualiza `YoutubeVideoStat`.
- **casamento** vídeo↔corte: por `Corte.youtube_video_id` e, na falta, por
  título normalizado (heurístico, marcado `match_por_titulo`).
- **staleness**: o status informa `sincronizado_em` e se está velho; como o sync
  é idempotente, pode ser redisparado à vontade; `sincronizar_periodicamente`
  (D-994) o redispara sozinho, e a última falha vai no status para a tela avisar.
- **pendência** (RN-57): o que só se resolve reconectando o YouTube não é erro da
  sincronização; fica no status do canal enquanto durar, sem alarme a cada rodada.
- **levantamentos**: duração×retenção e título×desempenho (JSON/CSV), o insumo
  para calibrar os próximos cortes.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable
from datetime import datetime

from app.core import channel_paths
from app.core.logging import operational_error, operational_info
from app.database import AsyncSessionLocal
from app.domain.publicacao import youtube_stats as dom
from app.infrastructure import youtube_analytics
from app.infrastructure.youtube_analytics import YoutubeAnalyticsError
from app.models import Corte, MetadadoCorte, YoutubeVideoStat
from app.services import curvas_de_retencao, medida_28_dias, sincronizacao
from app.services.tasks import fire_and_forget
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Além de quantos dias sem sincronizar o levantamento é considerado "velho".
# Só um sinal para a UI/relatório: o sync pode ser refeito quando o operador
# quiser (upsert idempotente).
DIAS_STALE = 7

# D-994: sync sozinha. A 1ª rodada espera o boot assentar; depois, uma por dia
# (o limiar de "velho" é de 7 dias, então há folga para falhas passageiras).
INTERVALO_SYNC_SEG = 24 * 3600
ESPERA_INICIAL_SYNC_SEG = 60
# Teto de uma rodada: a API do Google já deu travada de rede sem erro.
TIMEOUT_SYNC_SEG = 600

# Janela do relatório do Analytics: do começo do YouTube até hoje = lifetime.
_DATA_INICIO_LIFETIME = "2005-01-01"


# Última falha da sync (limpa quando uma sync dá certo). Em memória de propósito: a
# rodada periódica a repõe logo após o boot, e a causa é sempre a de agora.
_ultima_falha: dict | None = None
# O token do canal em que ela aconteceu: no outro canal, ela não diz nada.
_token_da_falha = ""

# A sincronização de depois do login pode cruzar com a do botão ou a diária, e duas
# ao mesmo tempo inseririam o mesmo vídeo duas vezes.
_uma_sync_por_vez = asyncio.Lock()

_CANAL_TROCADO = {
    "status": "erro",
    "precisa_reautorizar": False,
    "mensagem": (
        "O canal foi trocado, mas o banco aberto ainda é o do anterior. Feche e abra o app "
        "para sincronizar as estatísticas."
    ),
}


def _registrar_falha(mensagem: str, *, precisa_reautorizar: bool) -> None:
    global _ultima_falha, _token_da_falha
    _ultima_falha = _falha(mensagem, precisa_reautorizar=precisa_reautorizar)
    _token_da_falha = str(channel_paths.youtube_token_path())


def _falha(mensagem: str, *, precisa_reautorizar: bool) -> dict:
    return {
        "mensagem": mensagem,
        "precisa_reautorizar": precisa_reautorizar,
        "em": datetime.utcnow().isoformat(),
    }


def _falha_do_canal_ativo() -> dict | None:
    """A última falha do canal ativo ou, sem ela, a permissão que falta no token dele."""
    if _ultima_falha and _token_da_falha == str(channel_paths.youtube_token_path()):
        return _ultima_falha
    if youtube_analytics.falta_a_permissao():
        return _falha(youtube_analytics.FALTA_A_PERMISSAO, precisa_reautorizar=True)
    return None


def _limpar_falha() -> None:
    global _ultima_falha
    _ultima_falha = None


class YoutubeStatsService:
    @staticmethod
    async def verificar_credenciais() -> dict:
        """Pré-checa o token/escopo SEM disparar o sync pesado.

        Usado pelo endpoint de sync para responder na hora com instrução clara
        quando falta o escopo de analytics, em vez de sumir com o erro dentro de
        uma task fire-and-forget.
        """
        if _banco_e_de_outro_canal():
            return _CANAL_TROCADO
        try:
            await asyncio.to_thread(youtube_analytics.carregar_credenciais)
        except YoutubeAnalyticsError as exc:
            _registrar_falha(str(exc), precisa_reautorizar=exc.precisa_reautorizar)
            return _erro(exc)
        return {"status": "ok"}

    @staticmethod
    async def sincronizar() -> dict:
        """Varre uploads do canal + métricas lifetime e faz upsert local.

        Erro de token/escopo NÃO levanta: devolve `{status: erro, ...}` para o
        chamador (ou para o log, quando roda em background)."""
        async with _uma_sync_por_vez:
            return await YoutubeStatsService._sincronizar_o_canal_ativo()

    @staticmethod
    async def _sincronizar_o_canal_ativo() -> dict:
        if _banco_e_de_outro_canal():
            return _CANAL_TROCADO
        try:
            creds = await asyncio.to_thread(youtube_analytics.carregar_credenciais)
        except YoutubeAnalyticsError as exc:
            if exc.precisa_reautorizar:
                operational_info("YouTubeStats", f"Estatísticas em espera: {exc}")
            else:
                operational_error("YouTubeStats", f"Sync abortado: {exc}")
            _registrar_falha(str(exc), precisa_reautorizar=exc.precisa_reautorizar)
            return _erro(exc)

        start_date, end_date = _janela_lifetime()
        try:
            canal_id, uploads = await asyncio.to_thread(youtube_analytics.listar_uploads, creds)
            metricas = await asyncio.to_thread(
                youtube_analytics.metricas_lifetime,
                creds,
                video_ids=[u.video_id for u in uploads],
                start_date=start_date,
                end_date=end_date,
            )
        except YoutubeAnalyticsError as exc:
            operational_error("YouTubeStats", f"Sync falhou: {exc}")
            _registrar_falha(str(exc), precisa_reautorizar=exc.precisa_reautorizar)
            return _erro(exc)

        agora = datetime.utcnow()
        async with AsyncSessionLocal() as db:
            total = await _upsert(db, canal_id, uploads, metricas, sincronizado_em=agora)
            casamento = await _casar_com_cortes(db)
            await db.commit()

        _limpar_falha()
        operational_info(
            "YouTubeStats",
            f"Sync concluído: {total} vídeos "
            f"({casamento['por_video_id']} casados por id, "
            f"{casamento['por_titulo']} por título).",
        )
        return {
            "status": "ok",
            "total": total,
            "com_metricas": sum(1 for u in uploads if u.video_id in metricas),
            "casados_por_video_id": casamento["por_video_id"],
            "casados_por_titulo": casamento["por_titulo"],
            "sincronizado_em": agora.isoformat(),
        }

    @staticmethod
    async def status(db: AsyncSession) -> dict:
        """Panorama do último sync + a lista de vídeos (para a UI e o relatório)."""
        stats = await _todos(db)
        ultimo = max((s.sincronizado_em for s in stats if s.sincronizado_em), default=None)
        return {
            "total": len(stats),
            "com_corte": sum(1 for s in stats if s.corte_id),
            "casados_por_titulo": sum(1 for s in stats if s.match_por_titulo),
            "sincronizado_em": ultimo.isoformat() if ultimo else None,
            "stale": _esta_stale(ultimo),
            "dias_desde_sync": _dias_desde(ultimo),
            "falha": await asyncio.to_thread(_falha_do_canal_ativo),
            "videos": [_serializar(s) for s in stats],
        }

    @staticmethod
    async def levantamento_duracao_retencao(db: AsyncSession) -> list[dict]:
        return dom.levantamento_duracao_retencao(await _videos_como_dicts(db))

    @staticmethod
    async def levantamento_titulo_desempenho(db: AsyncSession) -> list[dict]:
        return dom.levantamento_titulo_desempenho(await _videos_como_dicts(db))

    @staticmethod
    def csv_duracao_retencao(linhas: list[dict]) -> str:
        return dom.csv_duracao_retencao(linhas)

    @staticmethod
    def csv_titulo_desempenho(linhas: list[dict]) -> str:
        return dom.csv_titulo_desempenho(linhas)


async def sincronizar_periodicamente(
    *,
    espera_inicial_seg: float = ESPERA_INICIAL_SYNC_SEG,
    intervalo_seg: float = INTERVALO_SYNC_SEG,
    timeout_seg: float = TIMEOUT_SYNC_SEG,
) -> None:
    """Laço de fundo (D-994): sincroniza sozinho, para a falha não depender de o
    operador lembrar de clicar. Nunca morre por erro de uma rodada; só o
    cancelamento (fechar o app) o encerra."""
    await asyncio.sleep(espera_inicial_seg)
    while True:
        await _rodada_em_fundo(timeout_seg)
        # Cancelada no meio de um erro do banco, a rodada devolve o erro, e não o cancelamento.
        if (tarefa := asyncio.current_task()) and tarefa.cancelling():
            raise asyncio.CancelledError
        await asyncio.sleep(intervalo_seg)


def sincronizador_apos_login() -> Callable[[], None]:
    """O que o login do YouTube chama ao gravar o token novo (RN-57).

    O login termina numa thread; a sincronização usa o banco do event loop. Por isso
    quem pede o login captura o loop aqui, e a chamada só agenda a rodada nele.
    """
    laco = asyncio.get_running_loop()

    def agendar() -> None:
        fire_and_forget(_rodada_em_fundo(TIMEOUT_SYNC_SEG), name="youtube-stats-sync")

    def pela_thread_do_login() -> None:
        laco.call_soon_threadsafe(agendar)

    return pela_thread_do_login


# ── internos ────────────────────────────────────────────────────────────────


async def _rodada_em_fundo(timeout_seg: float) -> None:
    """Uma sincronização que ninguém espera: a falha vai para o aviso, e não sobe.

    Dando certo, segue a medida de 28 dias (RN-65), que tem prazo próprio e lê a lista
    de vídeos recém-gravada.
    """
    resultado = None
    try:
        async with asyncio.timeout(timeout_seg):
            resultado = await YoutubeStatsService.sincronizar()
    except TimeoutError:
        operational_error("YouTubeStats", f"Sync em fundo passou de {timeout_seg}s.")
        _registrar_falha(
            f"A sincronização passou do tempo limite ({timeout_seg:g}s). "
            "Ela tenta de novo na próxima rodada.",
            precisa_reautorizar=False,
        )
    except Exception as exc:  # noqa: BLE001 — o laço de fundo não pode morrer
        operational_error("YouTubeStats", f"Sync em fundo falhou: {exc}")
        _registrar_falha(f"Erro inesperado na sincronização: {exc}", precisa_reautorizar=False)
    if resultado and resultado["status"] == "ok":
        # A curva (RN-70) parte dos vídeos já medidos.
        if await medida_28_dias.medir_em_fundo():
            await curvas_de_retencao.buscar_em_fundo()


def _banco_e_de_outro_canal() -> bool:
    """O canal foi trocado e o app não reiniciou: token de um, banco do outro (D-629)."""
    return sincronizacao.canal_no_disco() != sincronizacao.canal_do_processo()


def _erro(exc: YoutubeAnalyticsError) -> dict:
    return {"status": "erro", "precisa_reautorizar": exc.precisa_reautorizar, "mensagem": str(exc)}


def _janela_lifetime() -> tuple[str, str]:
    return _DATA_INICIO_LIFETIME, datetime.utcnow().strftime("%Y-%m-%d")


async def _todos(db: AsyncSession) -> list[YoutubeVideoStat]:
    result = await db.execute(select(YoutubeVideoStat).order_by(YoutubeVideoStat.views.desc()))
    return list(result.scalars().all())


async def _upsert(
    db: AsyncSession,
    canal_id: str,
    uploads: list[youtube_analytics.VideoUpload],
    metricas: dict[str, youtube_analytics.VideoMetrica],
    *,
    sincronizado_em: datetime,
) -> int:
    """Upsert por `video_id`. Métricas ausentes neste sync preservam o último
    valor conhecido (não zeram um vídeo que só não teve dados nesta janela)."""
    result = await db.execute(select(YoutubeVideoStat))
    existentes = {s.video_id: s for s in result.scalars().all()}

    for upload in uploads:
        stat = existentes.get(upload.video_id)
        if stat is None:
            stat = YoutubeVideoStat(id=str(uuid.uuid4()), video_id=upload.video_id)
            db.add(stat)
            existentes[upload.video_id] = stat

        stat.canal_id = canal_id
        stat.titulo = upload.titulo
        stat.duracao_seg = upload.duracao_seg
        stat.publicado_em = upload.publicado_em
        stat.publico = upload.publico
        stat.sincronizado_em = sincronizado_em

        metrica = metricas.get(upload.video_id)
        if metrica is not None:
            stat.views = metrica.views
            stat.estimated_minutes_watched = metrica.estimated_minutes_watched
            stat.average_view_duration_seg = metrica.average_view_duration_seg
            stat.average_view_percentage = metrica.average_view_percentage
            stat.subscribers_gained = metrica.subscribers_gained

    await db.flush()
    return len(uploads)


async def _casar_com_cortes(db: AsyncSession) -> dict:
    """Liga cada `YoutubeVideoStat` a um corte local.

    Preferência absoluta ao vínculo por `Corte.youtube_video_id`
    (match_por_titulo=0). Só os cortes SEM video_id conhecido entram no índice de
    título; um vídeo órfão casa por título quando o título normalizado bate com
    exatamente UM desses cortes (match_por_titulo=1). Ambíguo → fica sem casar.
    """
    stats = await _todos(db)
    cortes = list((await db.execute(select(Corte))).scalars().all())
    metadados = {m.corte_id: m for m in (await db.execute(select(MetadadoCorte))).scalars().all()}

    corte_por_video_id = {c.youtube_video_id: c.id for c in cortes if c.youtube_video_id}
    cortes_por_titulo: dict[str, list[str]] = {}
    for corte in cortes:
        if corte.youtube_video_id:
            continue  # já casa por id — não vira alvo de casamento por título
        metadado = metadados.get(corte.id)
        bruto = (metadado.titulo_youtube if metadado and metadado.titulo_youtube else "") or (
            corte.titulo_proposto or ""
        )
        normalizado = dom.normalizar_titulo(bruto)
        if normalizado:
            cortes_por_titulo.setdefault(normalizado, []).append(corte.id)

    por_video_id = 0
    por_titulo = 0
    for stat in stats:
        corte_id = corte_por_video_id.get(stat.video_id)
        if corte_id is not None:
            stat.corte_id = corte_id
            stat.match_por_titulo = 0
            por_video_id += 1
            continue
        candidatos = cortes_por_titulo.get(dom.normalizar_titulo(stat.titulo), [])
        if len(candidatos) == 1:
            stat.corte_id = candidatos[0]
            stat.match_por_titulo = 1
            por_titulo += 1

    await db.flush()
    return {"por_video_id": por_video_id, "por_titulo": por_titulo}


async def _videos_como_dicts(db: AsyncSession) -> list[dict]:
    return [_serializar(s) for s in await _todos(db)]


def _serializar(stat: YoutubeVideoStat) -> dict:
    return {
        "video_id": stat.video_id,
        "canal_id": stat.canal_id,
        "titulo": stat.titulo,
        "duracao_seg": stat.duracao_seg,
        "publicado_em": stat.publicado_em.isoformat() if stat.publicado_em else None,
        "views": stat.views,
        "estimated_minutes_watched": stat.estimated_minutes_watched,
        "average_view_duration_seg": stat.average_view_duration_seg,
        "average_view_percentage": stat.average_view_percentage,
        "subscribers_gained": stat.subscribers_gained,
        "corte_id": stat.corte_id,
        "match_por_titulo": bool(stat.match_por_titulo),
        "sincronizado_em": stat.sincronizado_em.isoformat() if stat.sincronizado_em else None,
    }


def _esta_stale(ultimo: datetime | None) -> bool:
    if ultimo is None:
        return True
    return (datetime.utcnow() - ultimo).days >= DIAS_STALE


def _dias_desde(ultimo: datetime | None) -> int | None:
    if ultimo is None:
        return None
    return (datetime.utcnow() - ultimo).days
