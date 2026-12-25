"""O lote de publicação: vários shorts, várias plataformas, cada uma no seu passo (D-564).

## Por que uma RAIA por plataforma, e não uma fila só

Porque uma fila só anda no passo da mais lenta. O YouTube sobe sozinho em um
minuto; o TikTok termina esperando o clique do operador, que pode demorar meia
hora. Enfileirados juntos, o YouTube ficaria parado por uma razão que não é
dele — e o lote inteiro pareceria travado.

Então cada plataforma tem sua raia, com seu worker. Entre raias, paralelo. Dentro
da raia, série — e a série não é preciosismo: no TikTok ela é FÍSICA. A vigília
que detecta a publicação procura "a aba que está em /upload" (D-546), e com duas
abas subindo ao mesmo tempo ela não sabe qual é qual. Duas de uma vez marcariam
o vídeo errado como publicado, e é a marca que libera a limpeza do MP4 (D-512).

## O que este serviço NÃO decide

O ritmo. Quantos cabem hoje, quanto esperar entre um e outro e se há um humano
no fim — isso mora em `domain/publicacao/ritmo_publicacao.py`, puro e testável sem rede.
Aqui é só o braço que executa e guarda o resultado.

## Um lote de cada vez

Não por limitação técnica, mas porque é um operador só, com um Chrome só e uma
conta só de cada plataforma. Dois lotes concorrentes disputariam a mesma aba e a
mesma cota, e o segundo estragaria o primeiro sem que ninguém tivesse pedido.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime
from functools import partial

from app.database import AsyncSessionLocal
from app.domain.publicacao.conta_do_destino import CANAL_TROCADO
from app.domain.publicacao.publicacao import ModoPublicacao, Plataforma
from app.domain.publicacao.ritmo_publicacao import (
    ESTADOS_DO_OPERADOR,
    Cadencia,
    EstadoItem,
    cadencia_de,
    motivo_para_parar,
)
from app.models import PublicacaoShort
from app.services import (
    abas_do_robo,
    destinos_assistidos,
    destinos_shorts,  # noqa: F401 — registra os destinos
    envio_unico,
    erros_do_robo,
    publicacao_destinos,
    publicacao_no_tiktok,
    registro_do_lote,
)

# D-908: o que o lote É mora em módulo próprio; quem importava daqui continua podendo.
from app.services.causa_do_erro_do_robo import mensagem_do_erro, mensagem_para_a_tela
from app.services.depois_do_envio import DESFECHO, DepoisDoEnvio, gravar_o_link
from app.services.itens_do_lote import (  # noqa: F401
    CONFERINDO_O_ANTERIOR,
    JA_PUBLICADO,
    NAO_DEU_PARA_CONFERIR,
    NAO_DEU_PARA_CONFIRMAR,
    SEM_DATA_NA_AGENDA,
    AgendaDoLote,
    ItemDoLote,
    Lote,
    LoteEmAndamento,
    OpcoesDoLote,
    agendamento_do_item,
    com_avisos,
    escolher_recado_da_aba,
    estado_da_falha,
    recado_do_pacote,
)
from app.services.publicacao_destinos import Destino
from app.services.registro_do_lote import (  # noqa: F401 — historico: o router lê por aqui
    ALVO_CORTE,
    ALVO_SHORT,
    CONFIRMADO_A_MAO,
    historico_do_corte,
)
from app.services.registro_do_lote import ja_publicados as _ja_publicados
from app.services.registro_do_lote import publicados_hoje as _publicados_hoje
from app.services.registro_do_lote import rotulos_dos_alvos as _rotulos_dos_alvos
from app.services.tasks import fire_and_forget

logger = logging.getLogger(__name__)

# D-894: (alvo, plataforma) cuja aba está sendo conferida depois do clique em
# Publicar. Enquanto a vigília dura, um lote novo pula o alvo: subi-lo de novo
# seria o post duplicado.
_conferindo: set[tuple[str, Plataforma]] = set()


_lote_atual: Lote | None = None


def lote_atual() -> Lote | None:
    return _lote_atual


async def criar(
    *,
    alvos: list[tuple[str, str]],
    plataformas: list[Plataforma],
    opcoes: OpcoesDoLote | None = None,
    agenda: AgendaDoLote | None = None,
) -> Lote:
    """Monta o lote e solta uma raia por plataforma.

    `alvos` são pares `(alvo_tipo, alvo_id)` na ordem em que o operador escolheu
    — a ordem da tela é a ordem da fila, porque foi ela que ele pensou.

    O que já subiu entra como `PULADO`, e não some da lista: ver "já está no
    TikTok" é resposta; um item que desaparece é dúvida.

    D-908: com `agenda`, cada item leva a própria data. Item que ficou sem
    data na agenda (não coube no horizonte, e o operador não ajustou) também
    entra como `PULADO`: subi-lo "agora" desfaria o
    espaçamento que a agenda existe para garantir.
    """
    global _lote_atual

    if _lote_atual is not None and not _lote_atual.terminou:
        raise LoteEmAndamento("Ja existe um lote em andamento. Espere ele terminar ou cancele.")

    senhas = envio_unico.senhas_dos_que_sobem()  # RN-67: antes de ler o banco
    lote = Lote(str(uuid.uuid4()), datetime.utcnow(), opcoes=opcoes or OpcoesDoLote())
    publicados = {} if lote.opcoes.republicar else await _ja_publicados([a for _, a in alvos])
    rotulos = await _rotulos_dos_alvos(alvos)

    for alvo_tipo, alvo_id in alvos:
        for plataforma in plataformas:
            ja_foi = plataforma.value in publicados.get(alvo_id, set())
            conferindo = (alvo_id, plataforma) in _conferindo
            agendamento = agendamento_do_item(agenda, alvo_id, plataforma)
            sem_data = agenda is not None and agendamento is None
            pulado = (
                CONFERINDO_O_ANTERIOR
                if conferindo
                else JA_PUBLICADO
                if ja_foi
                else SEM_DATA_NA_AGENDA
                if sem_data
                else ""
            )
            item = ItemDoLote(
                alvo_tipo=alvo_tipo,
                alvo_id=alvo_id,
                plataforma=plataforma,
                rotulo=rotulos.get(alvo_id, alvo_id[:8]),
                registro_id=str(uuid.uuid4()),
                estado=EstadoItem.PULADO if pulado else EstadoItem.AGUARDANDO,
                detalhe=pulado,
                agendamento=agendamento or lote.opcoes.agendamento,
                senha=senhas.get((alvo_id, plataforma.value)),
            )
            lote.itens.append(item)

    await registro_do_lote.gravar_itens(lote)
    _lote_atual = lote

    for plataforma in lote.plataformas:
        robo = _robo_do_lote(plataforma, lote.opcoes)  # D-1003: no fim, as abas dele saem
        fire_and_forget(
            abas_do_robo.no_lote(robo and robo.fechar_abas, _rodar_raia(lote, plataforma)),
            name=f"publicar-{plataforma.value}-{lote.id[:8]}",
        )
    return lote


async def cancelar() -> Lote | None:
    """Interrompe o lote atual — na hora, e não no próximo item. Devolve o lote.

    D-591: antes isto só ligava uma bandeira, e a raia só a lia ANTES de começar
    o item seguinte. Com o robô esperando o clique do operador (vigília de até
    meia hora), ninguém lia: a tela continuava igual e o botão parecia morto.

    Agora os que esperam viram CANCELADO no ato, e o item em curso recebe o
    sinal de largar a vigília. A aba que o robô preparou continua aberta — e o
    item fica em SUA_VEZ, com o "publiquei" à mão, porque o operador pode ter
    publicado antes de cancelar. O item em CONFERIR segue vigiado (D-894):
    cancelar a fila não diz que o post não saiu.
    """
    lote = _lote_atual
    if lote is None or lote.terminou:
        return None

    lote.cancelado = True
    for item in lote.itens:
        if item.estado is EstadoItem.AGUARDANDO:
            await _mudar(item, EstadoItem.CANCELADO, detalhe="lote cancelado")
        elif item.estado is not EstadoItem.CONFERIR:
            item.espera.set()
    logger.info("[Lote] cancelado a pedido do operador")
    return lote


async def _rodar_raia(lote: Lote, plataforma: Plataforma) -> None:
    """A raia de UMA plataforma: um item por vez, respeitando a cadência dela."""
    ritmo = cadencia_de(plataforma)
    saldo = await _publicados_hoje(plataforma)
    destino = None

    for item in lote.da_plataforma(plataforma):
        if item.estado is not EstadoItem.AGUARDANDO:
            continue
        if lote.cancelado:
            await _mudar(item, EstadoItem.CANCELADO, detalhe="lote cancelado")
            continue
        if lote.trocou_de_canal:
            await _mudar(item, EstadoItem.ERRO, detalhe=CANAL_TROCADO)
            continue

        parada = motivo_para_parar(publicados_hoje=saldo, cadencia=ritmo)
        if parada:
            lote.avisos[plataforma.value] = parada
            await _mudar(item, EstadoItem.AGUARDANDO, detalhe=parada)
            break

        destino = _destino_do_item(item, lote)
        final = await _publicar_item(item, destino, ritmo, lote.opcoes)

        if final is EstadoItem.PUBLICADO:
            saldo += 1
        elif (
            final in (EstadoItem.ERRO, EstadoItem.CONFERIR)
            and destino.modo is ModoPublicacao.ASSISTIDO
        ):
            # O robô tropeçou. A causa é quase sempre COMPARTILHADA — sessão caída,
            # layout novo, Chrome fechado, o aviso que segurou o Publicar (D-894) — e
            # insistir só abriria mais cinco janelas para falhar do mesmo jeito. Parar
            # aqui deixa a fila intacta para quando o motivo for resolvido.
            lote.avisos[plataforma.value] = f"{item.detalhe} Os que faltam ficaram esperando."
            break

    await _mostrar_se_for_a_vez(lote.da_plataforma(plataforma), destino)


async def _mostrar_se_for_a_vez(itens: list[ItemDoLote], destino: Destino | None) -> None:
    """D-799: abas prontas ou erro (o login é na janela, D-1010): ela volta à tela, sem pular."""
    esperando = any(i.estado in ESTADOS_DO_OPERADOR or i.estado is EstadoItem.ERRO for i in itens)
    if esperando and isinstance(destino, destinos_assistidos.DestinoAssistido):
        await destino.mostrar_janela()


def _destino_do_item(item: ItemDoLote, lote: Lote) -> Destino:
    """O transporte deste item: o registrado, ou o robô quando o lote pediu.

    O registro global fica INTACTO de propósito. Trocá-lo faria o botão avulso
    de cada short (o painel da D-468) passar a abrir o Chrome sem ninguém ter
    pedido — o assistido é uma escolha DO LOTE, e só dele.
    """
    robo = _robo_do_lote(item.plataforma, lote.opcoes)
    agendamento = item.agendamento_efetivo(lote.opcoes.agendamento)
    if robo is None:
        return publicacao_destinos.com_agendamento(
            publicacao_destinos.obter_destino(item.plataforma), agendamento
        )

    async def ao_ficar_pronta(avisos: Sequence[str] = ()) -> None:
        # D-588: os avisos entram JUNTO do "sua vez", e não depois. É durante a
        # espera que o operador pode agir — pôr a capa que o robô não pôs, por
        # exemplo; no fim da vigília o post já saiu sem ela.
        recado = escolher_recado_da_aba(item.agendamento_efetivo(lote.opcoes.agendamento))  # D-1281
        await _mudar(item, EstadoItem.SUA_VEZ, detalhe=com_avisos(recado, avisos))

    async def ao_abrir_na_segunda(primeira: Exception) -> None:
        await erros_do_robo.registrar(erros_do_robo.envio_do_item(item), primeira, resolvido=True)

    return robo(
        item.plataforma,
        publicar_sozinho=lote.opcoes.publicar_sozinho,
        ao_ficar_pronta=ao_ficar_pronta,
        ao_abrir_na_segunda=ao_abrir_na_segunda,
        agendamento=agendamento,
        parar_espera=item.espera,
        # D-799: a raia não espera o operador publicar para subir o próximo.
        sem_esperar=True,
    )


def _robo_do_lote(plataforma: Plataforma, opcoes: OpcoesDoLote):
    """A classe do destino assistido desta plataforma, ou `None`.

    Um mapa e não uma cadeia de `if`: quando a terceira plataforma ganhar robô,
    o que muda é uma linha de dado — e a raia continua sem saber de nenhuma.
    """
    robos = {
        Plataforma.TIKTOK: (opcoes.tiktok_assistido, destinos_assistidos.DestinoTikTokAssistido),
        Plataforma.TIKTOK_HORIZONTAL: (
            opcoes.tiktok_assistido,
            destinos_assistidos.DestinoTikTokAssistido,
        ),
        Plataforma.INSTAGRAM_REELS: (
            opcoes.instagram_assistido,
            destinos_assistidos.DestinoInstagramReelsAssistido,
        ),
    }
    ligado, classe = robos.get(plataforma, (False, None))
    return classe if ligado else None


async def _publicar_item(
    item: ItemDoLote, destino: Destino, ritmo: Cadencia, opcoes: OpcoesDoLote
) -> EstadoItem:
    """Prepara e entrega UM item, e devolve onde ele parou.

    Os três modos terminam em lugares diferentes, e a diferença é o ponto:

      - **API** termina PUBLICADO — o vídeo está no ar;
      - **ASSISTIDO** bloqueia até o operador clicar; volta PUBLICADO se a
        vigília viu acontecer, ou SUA_VEZ se não deu para saber;
      - **MANUAL** termina em SUA_VEZ, com a pasta pronta.

    Chamar os três de "concluído" seria dizer que o Reels está no ar quando ele
    está numa pasta esperando o celular.
    """
    # RN-51, RN-67: o botão do short pode tê-lo enviado enquanto ele esperava a vez.
    senha = envio_unico.pedido() if item.senha is None else item.senha
    if not opcoes.republicar and await registro_do_lote.ja_saiu(item):
        await _mudar(item, EstadoItem.PULADO, detalhe=JA_PUBLICADO)
        return EstadoItem.PULADO

    # RN-67: o modo vai à linha quando o envio começa; preparar ainda não é enviar.
    await _mudar(item, EstadoItem.PREPARANDO)
    item.modo = destino.modo.value
    # RN-51: só o banco sabe antes da capa; terminado já, o item perderia o aviso na tela.
    envio = (item.registro_id, item.alvo_tipo, item.alvo_id, item.plataforma)
    no_ar = partial(registro_do_lote.gravar_no_ar, *envio, item.modo)
    try:
        contexto = await publicacao_destinos.montar_contexto_do_alvo(item.alvo_tipo, item.alvo_id)
        pacote = await publicacao_destinos.preparar_envio(
            destino, contexto, sem_capa=opcoes.sem_capa
        )
        item.publicar_na_hora(destino.na_hora_porque)  # D-1281: largou a data (RN-46)
        pacote = replace(pacote, ao_subir=no_ar)
        resultado = await envio_unico.do_item(
            *envio, destino.modo, lambda: destino.publicar(pacote), senha
        )
    except destinos_assistidos.ConferirNaAba as exc:
        _conferindo.add((item.alvo_id, item.plataforma))  # antes: CONFERIR já termina o lote
        await _mudar(item, EstadoItem.CONFERIR, detalhe=str(exc))
        vigilia = _vigiar(item, exc.destino, exc.marca, EstadoItem.CONFERIR, NAO_DEU_PARA_CONFERIR)
        fire_and_forget(abas_do_robo.no_lote(exc.destino.fechar_abas, vigilia), name="conferir-aba")
        return EstadoItem.CONFERIR
    except Exception as exc:  # noqa: BLE001 — a raia reporta e decide se segue
        motivo = mensagem_do_erro(exc)
        logger.warning(
            "[Lote] %s em %s falhou: %s", item.alvo_id[:8], item.plataforma.value, motivo
        )
        estado = estado_da_falha(exc)
        await _mudar(item, estado, detalhe=mensagem_para_a_tela(exc), falha=exc)
        return estado

    avisos = resultado.get("avisos") or []
    if destino.modo is ModoPublicacao.API:
        await _terminar_no_ar(item, no_ar, str(resultado.get("url", "")), avisos)
        return EstadoItem.PUBLICADO

    if destino.modo is ModoPublicacao.ASSISTIDO:
        if resultado.get("marca") and isinstance(destino, destinos_assistidos.DestinoAssistido):
            # Já está em SUA_VEZ (`ao_ficar_pronta`); a raia segue, a vigília fica.
            recado = com_avisos(NAO_DEU_PARA_CONFIRMAR, avisos)
            vigilia = _vigiar(item, destino, resultado["marca"], EstadoItem.SUA_VEZ, recado)
            fire_and_forget(abas_do_robo.no_lote(destino.fechar_abas, vigilia), name="vigiar-aba")
            return EstadoItem.SUA_VEZ
        if resultado.get("publicado"):
            await _mudar(item, EstadoItem.PUBLICADO, detalhe=com_avisos("", avisos), publicado=True)
            return EstadoItem.PUBLICADO
        if item.estado is EstadoItem.PUBLICADO:
            # D-591: o operador clicou "publiquei" DURANTE a vigília, e foi isso
            # que a encerrou. Rebaixar para SUA_VEZ desfaria a confirmação dele.
            return EstadoItem.PUBLICADO
        # `False` aqui é "não sei", e não "não publicou" — a aba pode ter sido
        # fechada. Deixar em SUA_VEZ mantém o botão "publiquei" à mão, que é o
        # jeito barato de errar: marcar no escuro libera a limpeza do MP4.
        await _mudar(item, EstadoItem.SUA_VEZ, detalhe=com_avisos(NAO_DEU_PARA_CONFIRMAR, avisos))
        return EstadoItem.SUA_VEZ

    await _mudar(item, EstadoItem.SUA_VEZ, detalhe=recado_do_pacote(resultado, ritmo))
    return EstadoItem.SUA_VEZ


async def _terminar_no_ar(item: ItemDoLote, no_ar: Callable, url: str, avisos: list[str]) -> None:
    """D-588: com ressalva ainda é PUBLICADO, e ela (a capa que não entrou) aparece no item."""
    falhou = await gravar_o_link(item.alvo_tipo, url, 'Na Fila, marque "Publiquei".', no_ar)
    recado = com_avisos("", [*avisos, *falhou])
    fim = partial(_mudar, url=url, detalhe=recado, publicado=True)
    await DepoisDoEnvio(item.alvo_tipo).tentar(DESFECHO, fim, item, EstadoItem.PUBLICADO)


async def _vigiar(
    item: ItemDoLote,
    destino: destinos_assistidos.DestinoAssistido,
    marca: str,
    espera: EstadoItem,
    recado: str,
) -> None:
    """A vigília de UMA aba, em segundo plano, enquanto a raia sobe as outras (D-799).

    `espera` é onde o item aguarda o operador: SUA_VEZ, ou CONFERIR depois do
    clique do robô em Publicar (D-894), que libera o alvo para um lote novo no fim.
    """
    try:
        if await destino.aguardar(marca):
            await _mudar(item, EstadoItem.PUBLICADO, publicado=True)
        elif item.estado is espera:
            # "Não sei", e não "não publicou" — o botão "publiquei" continua à mão.
            await _mudar(item, espera, detalhe=recado)
    finally:
        _conferindo.discard((item.alvo_id, item.plataforma))


async def _mudar(
    item: ItemDoLote,
    estado: EstadoItem,
    *,
    detalhe: str = "",
    url: str = "",
    publicado: bool = False,
    falha: Exception | None = None,
) -> None:
    """Move o item e grava o mesmo movimento no banco, num gesto só.

    Os dois juntos de propósito: um estado em memória que o banco não conhece
    some no primeiro restart, e um lote de TikTok dura horas. O erro do robô vai na
    mesma transação: um envio em ERRO do robô tem sempre a sua categoria (RN-55).
    """
    item.estado = estado
    if detalhe:
        item.detalhe = detalhe
    elif publicado:
        item.detalhe = item.recado_de_publicado()
    if url:
        item.url = url

    async with AsyncSessionLocal() as db:
        registro = await db.get(PublicacaoShort, item.registro_id)
        if registro is None:
            return
        registro.estado = estado.value
        registro.modo = item.modo
        registro.detalhe = item.detalhe
        registro.agendado_para = item.agendado_para_utc()
        registro.url = item.url
        if publicado:
            registro.publicado_em = datetime.utcnow()
        if falha is not None and estado is EstadoItem.ERRO:
            erros_do_robo.anotar(db, erros_do_robo.envio_do_item(item), falha)
        await db.commit()
    if publicado:
        await publicacao_no_tiktok.marcar_corte_do_lote(
            item.alvo_tipo, item.alvo_id, item.plataforma
        )


async def confirmar(
    alvo_id: str,
    plataforma: Plataforma,
    *,
    alvo_tipo: str = ALVO_SHORT,
    url: str = "",
) -> bool:
    """Marca à mão que ESTE item subiu — o "publiquei" do destino manual.

    Existe porque `SUA_VEZ` não é um estado que a máquina saiba encerrar sozinha
    no Instagram: o upload acontece no celular do operador, longe daqui.

    D-603: e ela também NASCE aqui quando não há linha nenhuma. O caminho comum
    da falha é o robô quebrar no meio (um seletor que mudou, a aba fechada) e o
    operador terminar no app, na mão — e nesse caso o registro pendente pode nem
    existir, porque o vídeo nunca entrou num lote. Sem isto, o "já publiquei"
    dele não tinha onde ser guardado, e o short ficava eternamente na fila.

    Idempotente de propósito: um segundo clique num item já publicado devolve
    True sem gravar de novo. Uma linha duplicada com `publicado_em` inflaria a
    cota do dia, que é contada exatamente por esse campo.
    """
    tipo_gravado = await registro_do_lote.gravar_confirmacao(alvo_id, plataforma, alvo_tipo, url)
    if tipo_gravado is None:
        return True
    await publicacao_no_tiktok.marcar_corte_do_lote(tipo_gravado, alvo_id, plataforma)

    if _lote_atual is not None:
        for item in _lote_atual.itens:
            if item.alvo_id == alvo_id and item.plataforma is plataforma:
                item.estado = EstadoItem.PUBLICADO
                item.detalhe = CONFIRMADO_A_MAO
                # D-591: e solta a vigília. Sem isto a raia seguia esperando a
                # aba por até meia hora, com o item já marcado, e os seguintes
                # parados — exatamente o "subiu o primeiro e o resto travou".
                item.espera.set()
    return True
