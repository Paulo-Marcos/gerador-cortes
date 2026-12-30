"""A fila dos pedidos de capa ao ChatGPT (D-898).

Até a D-898 o pedido era uma requisição longa presa ao modal: o modal esperava a
imagem, salvava a capa e mostrava o erro. Fechou o modal, o erro sumia junto, e
a aba que o robô deixou aberta para o operador ler o motivo ficava sem dono.

Agora o pedido é um item de fila do backend. Quem pede recebe a ficha na hora;
o robô atende um por vez, entrega a imagem na capa certa e anota em que passo
está e por que parou. A Fila global publica esses itens (`jobs_globais`), e o
botão do modal lê o mesmo estado — qualquer tela vê o andamento.

A entrega é o mesmo caminho do Ctrl+V de cada capa (moldura do YouTube, montagem
do TikTok, arte do short): o robô continua sem saber o que cada capa faz.
"""

from __future__ import annotations

import asyncio
import logging
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import ErroDeDominio, NaoEncontrado, PedidoInvalido
from app.domain.corte.metadado_corte import leva_o_rotulo
from app.domain.short.capa_short import impedimento_da_capa
from app.domain.short.titulo_short import cita_o_rotulo
from app.models import Corte, MetadadoCorte, Short, UltimoPedidoDeCapa
from app.services import capa_no_chatgpt, capa_short, capa_tiktok, quadros_da_capa
from app.services.canal import capa_do_canal
from app.services.tasks import fire_and_forget
from app.services.thumbnail import ThumbnailService
from sqlalchemy import select

logger = logging.getLogger(__name__)

Destino = Literal["youtube", "tiktok", "short"]
EstadoDoPedido = Literal["aguardando", "rodando", "concluido", "erro", "cancelado"]

# Cada capa pede um quadro: a thumbnail é deitada, a arte do TikTok vai na faixa
# 4:5 da capa montada, e a capa do short ocupa a tela inteira.
PROPORCAO_DO_DESTINO: dict[Destino, str] = {"youtube": "16:9", "tiktok": "4:5", "short": "9:16"}

ETAPA_NA_FILA = "Na fila do ChatGPT"
ETAPA_QUADROS = "Tirando quadros do apresentador no vídeo"
ETAPA_SALVANDO = "Salvando na capa"
ETAPA_PRONTA = "Capa pronta"

# D-1100: o pedido gravado como ativo e ausente da memória é de um processo que
# já não existe. Ninguém vai terminá-lo, e a tela não pode seguir dizendo que está
# gerando.
MOTIVO_DO_REINICIO = (
    "O app reiniciou antes de a capa ficar pronta, e o pedido se perdeu. Peça de novo."
)


# O robô não sabe quanto falta: na Fila, o progresso é só o estado.
_PROGRESSO: dict[EstadoDoPedido, int] = {
    "aguardando": 0,
    "rodando": 50,
    "concluido": 100,
    "cancelado": 0,
    "erro": 0,
}


@dataclass
class PedidoDeCapa:
    id: str
    destino: Destino
    # O corte (YouTube, TikTok) ou o short que recebe a imagem.
    alvo_id: str
    # O corte de quem a capa é — é por ele que a Fila agrupa e nomeia.
    corte_id: str
    estado: EstadoDoPedido = "aguardando"
    etapa: str = ETAPA_NA_FILA
    erro: str = ""
    # O que o robô desenha. Fica no pedido (e não só na task) porque um prompt
    # mais novo da mesma capa o substitui enquanto ele espera a vez.
    prompt: str = ""
    pessoas: list[str] | None = None
    # Prompt que chegou com este já desenhando: vira o próximo pedido da capa.
    depois: tuple[str, list[str] | None] | None = None

    @property
    def ativo(self) -> bool:
        return self.estado in ("aguardando", "rodando")

    def para_a_fila(self) -> dict:
        """Os campos do `JobGlobal` da Fila global; o tipo diz qual capa é."""
        return {
            "id": f"chatgpt:{self.id}",
            "tipo": f"chatgpt_{self.destino}",
            "corte_id": self.corte_id,
            "estado": self.estado,
            "progresso": _PROGRESSO[self.estado],
            "etapa": self.etapa,
            "erro": self.erro,
        }

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "destino": self.destino,
            "alvo_id": self.alvo_id,
            "corte_id": self.corte_id,
            "estado": self.estado,
            "etapa": self.etapa,
            "erro": self.erro,
        }


# Só o último pedido de cada capa: o anterior já não diz nada sobre ela, e a
# memória fica do tamanho do número de capas, não do número de cliques.
_pedidos: dict[tuple[Destino, str], PedidoDeCapa] = {}
# A vez no robô. O estado "aguardando" só é verdade se a espera for aqui, e não
# dentro da thread do navegador.
_vez = asyncio.Lock()
# D-1100: o rastro de cada passo no banco, na ordem dos passos.
_uma_escrita_por_vez = asyncio.Lock()
_gravacoes: set[asyncio.Task] = set()


def listar() -> list[PedidoDeCapa]:
    return list(_pedidos.values())


def pedido_da_capa(destino: Destino, alvo_id: str) -> PedidoDeCapa | None:
    return _pedidos.get((destino, alvo_id))


async def ler_pedido(destino: Destino, alvo_id: str) -> PedidoDeCapa | None:
    """O que a tela mostra desta capa: a fila viva, ou o rastro gravado (D-1100).

    Na PROD, em 09/11/2026, o ChatGPT recusou uma capa vertical, e o backend
    reiniciou horas depois. A recusa morreu com a memória, a capa ficou faltando
    sem explicação, e a RN-26 segurou o TikTok em silêncio.
    """
    return pedido_da_capa(destino, alvo_id) or await _ler_gravado(destino, alvo_id)


def _gravar(pedido: PedidoDeCapa) -> None:
    """Deixa no banco do canal, por trás, o passo e o motivo deste pedido.

    Por trás porque a fila não pode esperar o disco entre um passo e outro do
    robô: o rastro é para a tela, e a capa vale mais que ele. A foto do pedido é
    tirada AGORA, e as escritas entram no banco na ordem em que foram pedidas.
    Só o pedido que ainda é o da capa grava; o substituído escreveria por cima
    do novo.
    """
    if _pedidos.get((pedido.destino, pedido.alvo_id)) is not pedido:
        return
    foto = UltimoPedidoDeCapa(
        destino=pedido.destino,
        alvo_id=pedido.alvo_id,
        pedido_id=pedido.id,
        corte_id=pedido.corte_id,
        estado=pedido.estado,
        etapa=pedido.etapa,
        erro=pedido.erro,
    )
    gravacao = _GravacaoInteira(_escrever(foto), name=f"rastro-da-capa-{pedido.id}")
    # A referência forte até o fim, que o loop só guarda a fraca; terminada, sai
    # do conjunto, senão ele guardaria cada passo de cada pedido até o reinício.
    _gravacoes.add(gravacao)
    gravacao.add_done_callback(_gravacoes.discard)


class _GravacaoInteira(asyncio.Task):
    """Uma gravação do rastro que o fim do loop não corta no meio (D-1103).

    O fim do `asyncio.run` (e o desligamento do backend) cancela toda task
    pendente antes de fechar o loop. Cortada no `connect`, a gravação deixava a
    thread do aiosqlite com trabalho na fila: ela respondia depois de o loop
    fechar e caía em "Event loop is closed" (de 20 a 44 por rodada dos testes d898/d929),
    e o último passo do pedido não chegava ao banco. Recusando o cancelamento,
    o loop a espera: são milissegundos.

    Fora do `fire_and_forget` (D-224) só por isso; o que ele dá aqui já está
    feito: a referência forte fica em `_gravacoes`, e `_escrever` loga a falha.
    """

    def cancel(self, msg: object | None = None) -> bool:
        return False


async def _escrever(foto: UltimoPedidoDeCapa) -> None:
    async with _uma_escrita_por_vez:
        try:
            async with AsyncSessionLocal() as db:
                await db.merge(foto)
                await db.commit()
        except Exception as exc:  # noqa: BLE001 — falhar aqui não pode parar o robô
            logger.warning(
                "[ChatGPT] não gravei o andamento da capa %s de %s: %s",
                foto.destino,
                foto.alvo_id[:8],
                exc,
            )


async def esperar_gravacoes() -> None:
    """Espera o banco alcançar a fila (quem lê o rastro logo depois de um passo)."""
    while pendentes := [t for t in _gravacoes if not t.done()]:
        await asyncio.gather(*pendentes, return_exceptions=True)


async def _ler_gravado(destino: Destino, alvo_id: str) -> PedidoDeCapa | None:
    try:
        async with AsyncSessionLocal() as db:
            linha = await db.get(UltimoPedidoDeCapa, (destino, alvo_id))
    except Exception as exc:  # noqa: BLE001 — sem rastro, a tela fica como antes
        logger.warning("[ChatGPT] não li o pedido da capa %s de %s: %s", destino, alvo_id[:8], exc)
        return None
    if linha is None:
        return None
    pedido = PedidoDeCapa(
        id=linha.pedido_id,
        destino=destino,
        alvo_id=alvo_id,
        corte_id=linha.corte_id,
        estado=cast(EstadoDoPedido, linha.estado),
        etapa=linha.etapa,
        erro=linha.erro,
    )
    if pedido.ativo:
        pedido.estado, pedido.erro = "erro", MOTIVO_DO_REINICIO
    return pedido


async def enfileirar(
    destino: Destino, alvo_id: str, prompt: str, pessoas: list[str] | None = None
) -> PedidoDeCapa:
    """Põe a capa na fila e devolve a ficha; pedir de novo a mesma capa não duplica."""
    # O que só o operador resolve volta na hora, em vez de virar um item da
    # fila que nasce condenado.
    if not prompt.strip():
        raise PedidoInvalido("Gere o prompt da capa primeiro.")
    if not capa_no_chatgpt.ler_configuracao()["projeto_url"]:
        raise PedidoInvalido("Configure o link do projeto do ChatGPT em Canais → Capas no ChatGPT.")
    # O corte ANTES de conferir a fila: conferir e registrar não podem ter um
    # `await` no meio, senão dois pedidos da mesma capa passam juntos pela
    # conferência e o robô desenha duas vezes (achado da pr-audit do #153).
    corte_id = await _corte_do_alvo(destino, alvo_id)
    if await _leva_o_rotulo(destino, alvo_id, prompt):  # RN-33 e RN-91
        raise PedidoInvalido("Este prompt leva um nome provisório. Gere o prompt de novo.")
    em_voo = pedido_da_capa(destino, alvo_id)
    if em_voo and em_voo.ativo:
        # O prompt mais recente vence (achado da pr-audit do #156): com o
        # "Gerar prompt" pedindo a imagem sozinho (D-899), refazer o prompt
        # com o robô ainda trabalhando é o gesto comum — e o novo não pode
        # sumir em silêncio, entregando a capa do prompt que o operador rejeitou.
        if em_voo.estado == "aguardando":
            em_voo.prompt, em_voo.pessoas = prompt, pessoas
        elif prompt != em_voo.prompt:
            em_voo.depois = (prompt, pessoas)
        return em_voo
    pedido = PedidoDeCapa(
        id=uuid.uuid4().hex[:12],
        destino=destino,
        alvo_id=alvo_id,
        corte_id=corte_id,
        prompt=prompt,
        pessoas=pessoas,
    )
    _pedidos[(destino, alvo_id)] = pedido
    fire_and_forget(_atender(pedido), name=f"capa-chatgpt-{pedido.id}")
    return pedido


async def pedir_sozinho(destino: Destino, alvo_id: str, prompt: str) -> None:
    """D-899: o "Gerar prompt" da capa já põe a imagem na fila, sem outro clique.

    Quem chama é quem atende o gesto (as rotas do prompt e o encadeamento do
    TikTok), e não os serviços das capas: eles são importados por esta fila
    para a entrega, e chamá-la de lá fecharia um ciclo.

    Quieto quando não dá: sem o projeto do ChatGPT no canal a integração está
    desligada, e uma falha aqui não pode custar o prompt já escrito.
    """
    if not capa_no_chatgpt.ler_configuracao()["projeto_url"]:
        return
    try:
        # A arte do TikTok nasce do prompt da thumbnail, que é quem traz as
        # pessoas reais (D-840); as outras capas as têm no próprio prompt.
        pessoas = (
            capa_no_chatgpt.nomes_do_elenco(await _prompt_da_thumbnail(alvo_id))
            if destino == "tiktok"
            else None
        )
        await enfileirar(destino, alvo_id, prompt, pessoas)
    except Exception as exc:  # noqa: BLE001 — o prompt já está salvo; a imagem fica no botão
        logger.warning("[ChatGPT] não pus a capa %s de %s na fila: %s", destino, alvo_id[:8], exc)


async def _prompt_da_thumbnail(corte_id: str) -> str:
    async with AsyncSessionLocal() as db:
        prompt = await db.scalar(
            select(MetadadoCorte.prompt_thumbnail).where(MetadadoCorte.corte_id == corte_id)
        )
    return prompt or ""


async def _corte_do_alvo(destino: Destino, alvo_id: str) -> str:
    """O corte de quem é a capa; a do short sem título não entra na fila (RN-91)."""
    if destino != "short":
        return alvo_id
    async with AsyncSessionLocal() as db:
        short = await db.get(Short, alvo_id)
        if short is None:
            raise NaoEncontrado(f"Short não encontrado: {alvo_id}")
        corte = await db.get(Corte, short.corte_id)
    titulo = short.titulo_sugerido or (corte.titulo_proposto if corte else "")
    falta = impedimento_da_capa(short.gancho_tela, titulo)
    if falta:
        raise PedidoInvalido(falta)
    return short.corte_id


async def _leva_o_rotulo(destino: Destino, alvo_id: str, prompt: str) -> bool:
    """Se a arte sairia com o nome provisório; a manchete tirada do título de verdade passa."""
    if not cita_o_rotulo(prompt):
        return False
    async with AsyncSessionLocal() as db:
        short = await db.get(Short, alvo_id) if destino == "short" else None
        corte = await db.get(Corte, short.corte_id if short else alvo_id)
        meta = await db.scalar(select(MetadadoCorte).where(MetadadoCorte.corte_id == alvo_id))
    if short and short.titulo_sugerido:
        return cita_o_rotulo(prompt, short.titulo_sugerido)
    return corte is None or leva_o_rotulo(prompt, corte, meta)


def cancelar(pedido_id: str) -> EstadoDoPedido | None:
    """Tira da fila o pedido que ainda espera a vez; diz em que estado ele estava.

    O que já está rodando não para: o robô está no meio de uma conversa no
    ChatGPT, numa thread do navegador — quem para é o operador, fechando a aba.
    `None` quando o pedido não existe mais.
    """
    pedido = next((p for p in _pedidos.values() if p.id == pedido_id), None)
    if pedido is None:
        return None
    estado = pedido.estado
    if estado == "aguardando":
        pedido.estado = "cancelado"
        pedido.etapa = "Cancelado na fila"
    return estado


async def _atender(pedido: PedidoDeCapa) -> None:
    _gravar(pedido)
    async with _vez:
        await _desenhar(pedido)
    if pedido.depois is not None:
        # Fora da vez: o próximo pedido espera a dele, atrás de quem já estava.
        prompt, pessoas = pedido.depois
        try:
            await enfileirar(pedido.destino, pedido.alvo_id, prompt, pessoas)
        except Exception as exc:  # noqa: BLE001 — o prompt segue salvo; a imagem fica no botão
            logger.warning("[ChatGPT] não refiz a capa %s: %s", pedido.alvo_id[:8], exc)


async def _desenhar(pedido: PedidoDeCapa) -> None:
    if pedido.estado == "cancelado":
        _gravar(pedido)
        return
    pedido.estado = "rodando"
    _gravar(pedido)

    def anunciar(etapa: str) -> None:
        # Chega da thread do navegador; trocar um str é atômico sob o GIL.
        pedido.etapa = etapa

    try:
        imagem, tipo = await _gerar(pedido, anunciar)
        pedido.etapa = ETAPA_SALVANDO
        await _entregar(pedido, imagem, f"chatgpt.{tipo.split('/')[-1]}")
    except Exception as exc:  # noqa: BLE001 — o motivo vai para a Fila, não para o log só
        pedido.estado = "erro"
        pedido.erro = _motivo(exc)
        _gravar(pedido)
        logger.warning(
            "[ChatGPT] capa %s de %s parou em '%s': %s",
            pedido.destino,
            pedido.alvo_id[:8],
            pedido.etapa,
            pedido.erro,
        )
        return
    pedido.estado = "concluido"
    pedido.etapa = ETAPA_PRONTA
    _gravar(pedido)
    logger.info("[ChatGPT] capa %s de %s pronta", pedido.destino, pedido.alvo_id[:8])


async def _gerar(pedido: PedidoDeCapa, anunciar: capa_no_chatgpt.Anunciar) -> tuple[bytes, str]:
    """A imagem do pedido; no modo apresentador, com os quadros da live (D-929).

    Os quadros vivem numa pasta temporária até o robô terminar: o navegador os
    lê do disco na hora de anexar.
    """
    proporcao = PROPORCAO_DO_DESTINO[pedido.destino]
    if capa_do_canal.protagonista() != "apresentador":
        return await capa_no_chatgpt.gerar_imagem(
            pedido.prompt, proporcao, pedido.pessoas, anunciar
        )
    with tempfile.TemporaryDirectory(prefix="quadros-capa-", ignore_cleanup_errors=True) as pasta:
        anunciar(ETAPA_QUADROS)
        quadros = await quadros_da_capa.quadros_do_apresentador(
            pedido.destino, pedido.alvo_id, Path(pasta)
        )
        if not quadros:
            return await capa_no_chatgpt.gerar_imagem(
                pedido.prompt, proporcao, pedido.pessoas, anunciar
            )
        return await capa_no_chatgpt.gerar_imagem_com_quadros(
            pedido.prompt, proporcao, pedido.pessoas, anunciar, quadros
        )


def _motivo(exc: Exception) -> str:
    """A frase pronta do robô e das capas; o resto vai com o tipo, que é a pista."""
    if isinstance(exc, ErroDeDominio | ValueError | capa_tiktok.CapaTikTokError) and str(exc):
        return str(exc)
    return f"O robô parou: {type(exc).__name__}: {exc}. Confira a janela do ChatGPT."


async def _entregar(pedido: PedidoDeCapa, imagem: bytes, nome: str) -> None:
    """O mesmo destino do Ctrl+V de cada capa."""
    if pedido.destino == "youtube":
        await ThumbnailService.upload_manual(pedido.alvo_id, imagem, nome)
    elif pedido.destino == "tiktok":
        await capa_tiktok.salvar_arte(pedido.alvo_id, imagem, nome)
        await capa_tiktok.gerar(pedido.alvo_id)
    else:
        await capa_short.subir_arte(pedido.alvo_id, imagem, nome)


def resetar() -> None:
    """Esvazia a fila e solta a vez (teste: cada `asyncio.run` é um loop novo)."""
    global _vez, _uma_escrita_por_vez
    _pedidos.clear()
    _vez = asyncio.Lock()
    _uma_escrita_por_vez = asyncio.Lock()
    _gravacoes.clear()
