"""A publicação assistida no TikTok, como caso de uso (D-706).

O robô (`tiktok_studio`) conduz o navegador; aqui fica o que o app decide em
volta dele: a legenda única do pacote, a vigília da aba até o operador publicar
e a marca de publicado no corte, que libera a limpeza do MP4 de entrega (D-512).
Morava no router de shorts.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Coroutine
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.publicacao.publicacao import (
    ModoPublicacao,
    Plataforma,
    legenda_unica,
    segurar_sem_capa_vertical,
)
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.domain.publicacao.tiktok_studio import Passo, RoteiroInterrompido, marca_da_aba
from app.models import Corte
from app.services import (
    avulso_na_fila,
    erros_do_robo,
    janela_do_robo,
    tiktok_studio,
)
from app.services.navegador_assistido import sessao_no_chrome
from app.services.nova_tentativa_do_robo import subir_com_nova_tentativa
from app.services.tasks import fire_and_forget

logger = logging.getLogger(__name__)

# D-893: os vídeos (corte ou short) com uma aba vigiada agora. Um segundo envio abriria outra aba
# de upload do MESMO vídeo — e, com o "publicar sozinho", outro post. A tela
# esquece o erro ao fechar o modal; quem recusa é o servidor.
_VIGIADOS: set[str] = set()


async def publicar_assistido(
    pacote: dict,
    *,
    corte_id: str = "",
    short_id: str = "",
    agendamento=None,
    publicar_sozinho: bool = False,
) -> dict:
    """Monta a legenda do pacote e entrega o roteiro ao navegador.

    Recebe o pacote JÁ montado em vez de montá-lo: assim o corte horizontal e o
    short vertical — que chegam por caminhos diferentes — compartilham este
    trecho sem que nenhum dos dois precise saber do outro. Um roteiro que para
    levanta `RoteiroInterrompido`, com o passo.

    D-834: `publicar_sozinho` é o interruptor do lote no botão de cada corte, e
    o robô segue a RN-26 — sem a capa confirmada, ele para e a aba fica vigiada.

    O short passa pelos mesmos passos do corte (RN-84), menos um: a marca de publicado
    dele é o próprio registro na fila, e não um campo do corte.
    """
    alvo_id = corte_id or short_id
    if alvo_id in _VIGIADOS:
        tipo = "corte" if corte_id else "short"
        raise PedidoInvalido(
            f"Este {tipo} já está numa aba do robô, esperando a publicação. Publique ou "
            f"feche aquela aba — o app marca o {tipo} sozinho quando o post aparecer."
        )
    # 2ª pr-audit: em curso desde JÁ — o upload leva minutos, e fechar e reabrir
    # o modal no meio dele não pode abrir outra aba do mesmo vídeo. Solta no fim
    # se nenhuma aba foi entregue; entregue, quem solta é a vigília.
    if alvo_id:
        _VIGIADOS.add(alvo_id)
    entregue = False
    try:
        resultado, entregue = await _subir_e_entregar(
            pacote, corte_id, short_id, agendamento, publicar_sozinho
        )
    except RoteiroInterrompido as exc:
        entregue = exc.passo == Passo.PUBLICAR
        raise
    finally:
        if not entregue:
            _VIGIADOS.discard(alvo_id)
    return resultado


async def _subir_e_entregar(
    pacote: dict, corte_id: str, short_id: str, agendamento, publicar_sozinho: bool
) -> tuple[dict, bool]:
    """O roteiro e a entrega da aba. Devolve o resultado e se a aba ficou vigiada."""
    legenda = legenda_unica(pacote.get("titulo", ""), pacote.get("descricao", ""))
    capa = pacote.get("capa") or ""
    # D-893: a etiqueta da aba, como no lote (D-564). Sem ela a vigília olhava a
    # PRIMEIRA aba de upload — a de outro corte — e podia marcar este sem ele
    # ter saído, liberando a limpeza do MP4 (D-512).
    marca = marca_da_aba(uuid4().hex[:12])
    sozinho, avisos = segurar_sem_capa_vertical(
        pacote.get("plataforma", ""), capa, publicar_sozinho
    )

    async def subir() -> dict:
        return await tiktok_studio.subir_assistido(
            video=Path(pacote["video"]),
            legenda=legenda,
            capa=Path(capa) if capa else None,
            marca=marca,
            agendamento=agendamento,
            publicar_sozinho=sozinho,
        )

    alvo_id = corte_id or short_id
    rede = Plataforma.TIKTOK_HORIZONTAL if corte_id else Plataforma.TIKTOK
    envio = erros_do_robo.Envio(
        "corte" if corte_id else "short",
        alvo_id,
        pacote.get("plataforma", ""),
        ModoPublicacao.ASSISTIDO.value,
    )
    registro_id = await avulso_na_fila.reservar(alvo_id, agendamento, rede) if alvo_id else ""
    try:
        relatorio = await _subir_contando_os_erros(envio, subir)
    except Exception as exc:
        # D-893: parar no PUBLICAR é parar depois do clique — o post pode ter
        # saído. A orientação manda conferir na aba; ela precisa estar na tela
        # e vigiada, senão o corte não se marca e o botão publica de novo.
        depois_do_clique = getattr(exc, "passo", None) == Passo.PUBLICAR
        if registro_id and depois_do_clique:
            recado = avulso_na_fila.CONFERIR_NA_ABA
            await avulso_na_fila.concluir(
                registro_id, alvo_id, EstadoItem.CONFERIR, agendamento, recado, rede
            )
        elif registro_id:
            await avulso_na_fila.soltar(registro_id)
        if depois_do_clique:
            await _entregar_a_aba_ao_operador(alvo_id, marca, rede)
        raise
    finally:
        avulso_na_fila.o_robo_parou(registro_id)
    relatorio = {**relatorio, "avisos": [*avisos, *relatorio.get("avisos", [])]}

    if relatorio.get("publicado"):
        # Quem apertou Publicar foi o robô: não há aba a vigiar nem janela a
        # mostrar, e a marca vem já — como o lote faz com o mesmo veredito.
        if corte_id:
            await marcar_corte_publicado(corte_id)
        if alvo_id:
            await avulso_na_fila.concluir(
                registro_id, alvo_id, EstadoItem.PUBLICADO, agendamento, plataforma=rede
            )
        return {**pacote, **relatorio, "legenda": legenda, "vigiando": False}, False

    if alvo_id:
        recado = avulso_na_fila.ESPERA_NA_ABA
        await avulso_na_fila.concluir(
            registro_id, alvo_id, EstadoItem.SUA_VEZ, agendamento, recado, rede
        )
    await _entregar_a_aba_ao_operador(alvo_id, marca, rede)
    return {**pacote, **relatorio, "legenda": legenda, "vigiando": bool(alvo_id)}, True


async def _subir_contando_os_erros(
    envio: erros_do_robo.Envio, subir: Callable[[], Awaitable[dict]]
) -> dict:
    """O envio avulso não deixa registro: sem esta linha, o erro dele não contaria (RN-55)."""

    async def ao_abrir_na_segunda(primeira: Exception) -> None:
        await erros_do_robo.registrar(envio, primeira, resolvido=True)

    try:
        return await subir_com_nova_tentativa(subir, ao_abrir_na_segunda=ao_abrir_na_segunda)
    except Exception as exc:
        # Parar no Publicar não é erro: o post pode ter saído, e o operador confere.
        if getattr(exc, "passo", None) != Passo.PUBLICAR:
            await erros_do_robo.registrar(envio, exc)
        raise


async def _entregar_a_aba_ao_operador(alvo_id: str, marca: str, rede: Plataforma) -> None:
    """A aba é a vez do operador: fica vigiada e a janela volta para a tela.

    D-546: a partir daqui o app FICA DE OLHO na aba. Quando o operador
    publicar, o vídeo se marca sozinho — ele nao precisa voltar aqui para
    clicar em "publiquei". Fire-and-forget porque a espera e de minutos e a
    requisicao ja tem o que devolver: prender o HTTP ate ele decidir publicar
    seguraria uma conexao por meia hora para nao entregar nada de novo.

    D-799: o Chrome do robô trabalha fora da tela; a janela volta para a tela
    — sem pular na frente dele.
    """
    if alvo_id and rede is Plataforma.TIKTOK_HORIZONTAL:
        vigiar_publicacao(alvo_id, marca)
    elif alvo_id:
        vigiar_short(alvo_id, marca)
    conexao = sessao_no_chrome(tiktok_studio.perfil_do_chrome())
    await asyncio.to_thread(janela_do_robo.mostrar, conexao)


async def confirmar_a_mao(corte_id: str) -> datetime:
    """O "publiquei" da linha do corte: a marca, e o fim da pendência dele na Fila (RN-84)."""
    publicado_em = await marcar_corte_publicado(corte_id)
    await avulso_na_fila.encerrar_a_mao(corte_id)
    return publicado_em


async def marcar_corte_publicado(corte_id: str) -> datetime:
    """Marca que o operador subiu ESTE corte para o TikTok (D-512).

    Precisa ser um passo explícito porque o TikTok é publicação manual — a API
    só posta em modo privado sem auditoria, então o app não tem como saber.

    A marca não é enfeite: a limpeza automática do `upload_ready/video.mp4` só
    roda quando TODOS os destinos publicaram. Antes ela apagava o arquivo no fim
    do upload do YouTube, e o TikTok — que sobe o MESMO MP4 — ficava sem
    material, sem volta a não ser render novo.
    """
    async with AsyncSessionLocal() as db, db.begin():
        corte = await db.get(Corte, corte_id)
        if not corte:
            raise NaoEncontrado(f"Corte {corte_id!r} nao encontrado")
        corte.tiktok_publicado_em = datetime.utcnow()
        return corte.tiktok_publicado_em


def vigiar_publicacao(corte_id: str, marca: str = "") -> asyncio.Task:
    """Fica de olho na aba do TikTok até o operador publicar (D-649).

    `asyncio.create_task` solto era um bug esperando a hora: o loop guarda a
    task por referência FRACA, e uma vigília de até 30 min sem dono pode ser
    recolhida pelo coletor de lixo no meio do caminho. Ela morreria calada, e o
    corte nunca se marcaria como publicado. `fire_and_forget` segura a
    referência e loga qualquer exceção.

    O nome não casa com nenhum prefixo da fila global de propósito: esperar o
    operador clicar em "Publicar" não é trabalho pesado para anunciar na tela.
    """
    return _vigiar(corte_id, _marcar_quando_publicar(corte_id, marca))


def vigiar_short(short_id: str, marca: str = "") -> asyncio.Task:
    """O mesmo para o short, que não tem marca no corte: só o registro dele fecha."""

    async def fechar() -> None:
        await avulso_na_fila.encerrar_pela_vigilia(short_id, Plataforma.TIKTOK)

    return _vigiar(short_id, _quando_publicar(short_id, marca, fechar))


def _vigiar(alvo_id: str, vigilia: Coroutine[None, None, None]) -> asyncio.Task:
    _VIGIADOS.add(alvo_id)
    return fire_and_forget(vigilia, name=f"tiktok-vigilia-{alvo_id[:8]}")


async def _marcar_quando_publicar(corte_id: str, marca: str = "") -> None:
    """Espera a publicacao e so entao marca o corte. Nunca marca no escuro.

    `aguardar_publicacao` devolve `False` tanto para "nao publicou" quanto para
    "nao consegui saber", e as duas dao no mesmo aqui: nao marcar. A marca
    LIBERA a limpeza automatica do `upload_ready/video.mp4` (D-512), entao um
    falso positivo apaga o arquivo e a volta e render novo. Errar para menos
    custa um clique no "publiquei".
    """

    async def marcar() -> None:
        await marcar_corte_publicado(corte_id)
        await avulso_na_fila.encerrar_pela_vigilia(corte_id)

    await _quando_publicar(corte_id, marca, marcar)


async def _quando_publicar(alvo_id: str, marca: str, marcar: Callable[[], Awaitable[None]]) -> None:
    try:
        if not await tiktok_studio.aguardar_publicacao(marca=marca):
            return
        await marcar()
        logger.info("[TikTokStudio] %s marcado como publicado", alvo_id[:8])
    except Exception as exc:  # noqa: BLE001 — tarefa de fundo nao derruba nada
        logger.warning("[TikTokStudio] nao consegui marcar %s: %s", alvo_id[:8], exc)
    finally:
        _VIGIADOS.discard(alvo_id)


async def marcar_corte_do_lote(alvo_tipo: str, alvo_id: str, plataforma: Plataforma) -> None:
    """D-799: o corte que subiu pelo lote ganha a MESMA marca do botão avulso.

    A tela do projeto e a limpeza do MP4 (D-512) leem `Corte.tiktok_publicado_em`,
    e não o registro do lote; sem isto o corte publicado seguiria "pendente" lá.
    """
    if alvo_tipo == "corte" and plataforma is Plataforma.TIKTOK_HORIZONTAL:
        await marcar_corte_publicado(alvo_id)
