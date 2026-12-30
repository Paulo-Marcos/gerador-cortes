"""RN-61: roda a cadeia da live no backend: as análises (RN-89 diz com quais IAs) e os trechos
dos cortes novos.
No fim vem o mapa de assuntos (RN-75), que só a live nova pede.

Morava em três lugares: a ingestão parava em `pronto` à espera de um clique, o "As duas"
era um laço no navegador (fechar a aba perdia a segunda IA) e os trechos dependiam de
baixar a legenda do YouTube de novo, o que nunca dava certo na live transcrita no
computador (RN-49). Aqui é uma tarefa de fundo só, que lê da live o que falta e anota
cada passo: reiniciar o backend no meio a retoma de onde parou.

Os trechos esperam as duas análises: a junção (RN-53) pode alargar um corte da primeira,
e gerar antes seria pagar duas vezes. Cada corte é sincronizado com a transcrição já
gravada, sem baixar nada.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, replace
from functools import partial

from app.core.por_loop import PorLoop
from app.core.tarefas_ativas import NOME_DA_CADEIA, NOME_DOS_ASSUNTOS
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.corte.juncao_das_analises import SEPARADOR_DE_MODELOS
from app.domain.projeto import cadeia_da_analise as dominio
from app.domain.projeto.cadeia_da_analise import (
    ASSUNTOS,
    INTERROMPIDA,
    TRECHOS,
    Cadeia,
    CorteDaCadeia,
    Situacao,
)
from app.domain.projeto.retomada_da_live import tem_transcricao_gravada
from app.infrastructure.disjuntor_ia import como_lote
from app.models import Corte, CorteSnapshot, Projeto, StatusCorte, StatusProjeto
from app.services import assuntos_da_live, encerramento, pedidos_por_fora, registro_da_cadeia
from app.services.analise import AnaliseService
from app.services.canal import ia_por_etapa
from app.services.ciclo_de_vida import live_a_analisar, mudar_projeto
from app.services.corte import CorteService
from app.services.depois_da_analise import (
    FOLGA_ENTRE_CORTES_SEG,
    esperar_os_trechos_pedidos_por_fora,
)
from app.services.tasks import esperar_as_tarefas, fire_and_forget
from app.services.transcricao_interrompida import concluir_apesar_de_cancelar
from sqlalchemy import func, select

logger = logging.getLogger(__name__)

COMECANDO = "comecando"
AGUARDANDO = "aguardando"

# Os status em que nenhum trabalho está mexendo na live.
_PARADA = (StatusProjeto.PRONTO, StatusProjeto.ANALISADO, StatusProjeto.ERRO)

_JA_EM_CURSO = "A análise desta live já está em andamento. Aguarde terminar."


@dataclass
class Andamento:
    """Em que passo a cadeia está agora. Só memória: o que falta está gravado na live."""

    etapa: str = COMECANDO
    trechos_feitos: int = 0
    trechos_total: int = 0


_em_curso: dict[str, Andamento] = {}

# Uma live analisada por vez: várias baixadas juntas fazem fila aqui.
_vez: PorLoop[asyncio.Lock] = PorLoop(asyncio.Lock)


def andamento(projeto_id: str) -> Andamento | None:
    return _em_curso.get(projeto_id)


@dataclass(frozen=True)
class EtapaDaCadeia:
    etapa: str
    situacao: Situacao
    motivo: str


@dataclass(frozen=True)
class SituacaoDaCadeia:
    """O que a tela mostra, aberta a qualquer momento: nada aqui depende de quem disparou."""

    em_curso: bool
    aguardando_a_vez: bool
    etapas: list[EtapaDaCadeia]
    trechos_feitos: int
    trechos_total: int
    pode_repetir: bool
    # RN-75: None quando não há mapa a esperar.
    assuntos: EtapaDaCadeia | None = None


async def situacao(projeto_id: str) -> SituacaoDaCadeia:
    async with AsyncSessionLocal() as db:
        # Só o começo da transcrição: a tela pergunta a cada 3 s, e a de uma live de horas
        # tem megabytes. Basta para distinguir a vazia (`[]`) da gravada.
        comeco = func.substr(func.trim(Projeto.transcricao_raw), 1, 16)
        linha = await db.execute(
            select(Projeto.cadeia_da_analise, Projeto.status, comeco).where(
                Projeto.id == projeto_id
            )
        )
        lida = linha.one_or_none()
    if lida is None:
        raise NaoEncontrado("Projeto não encontrado")
    gravada, status, transcricao = lida
    cadeia = dominio.ler(gravada)
    tem_transcricao = tem_transcricao_gravada(transcricao)
    parada = status in _PARADA
    passo = andamento(projeto_id)
    if cadeia is not None and passo is None and TRECHOS in cadeia.falhas:
        cadeia.conferir_os_trechos(len(await _cortes_sem_trechos(projeto_id, exceto={})))
    etapas = cadeia and [
        EtapaDaCadeia(
            etapa,
            cadeia.situacao(etapa, rodando=passo is not None and passo.etapa == etapa),
            cadeia.falhas.get(etapa, ""),
        )
        for etapa in (*cadeia.plano.analise, TRECHOS)
    ]
    assuntos = cadeia and cadeia.situacao_dos_assuntos(rodando=_separando_assuntos(passo))
    falta_algo = cadeia is not None and cadeia.incompleta
    return SituacaoDaCadeia(
        em_curso=passo is not None,
        aguardando_a_vez=passo is not None and passo.etapa == AGUARDANDO,
        etapas=etapas or [],
        trechos_feitos=passo.trechos_feitos if passo else 0,
        trechos_total=passo.trechos_total if passo else 0,
        pode_repetir=falta_algo and passo is None and parada and tem_transcricao,
        assuntos=EtapaDaCadeia(ASSUNTOS, assuntos, cadeia.falhas.get(ASSUNTOS, ""))
        if cadeia and assuntos
        else None,
    )


def _separando_assuntos(passo: Andamento | None) -> bool:
    return passo is not None and passo.etapa == ASSUNTOS


def recusar_se_em_curso(projeto_id: str) -> None:
    """Para os outros caminhos que analisam ou apagam cortes: um por vez na live."""
    if projeto_id in _em_curso:
        raise PedidoInvalido(_JA_EM_CURSO)


def recusar_se_ha_analise(projeto_id: str) -> None:
    """Para quem recomeça a análise: a resposta que ainda vem se misturaria à nova."""
    recusar_se_em_curso(projeto_id)
    if pedidos_por_fora.ha_analise(projeto_id):
        raise PedidoInvalido(_JA_EM_CURSO)


async def pedir(
    projeto_id: str,
    *,
    usar_diarizacao: bool = True,
    ias: tuple[ProviderIA, ...] | None = None,
) -> tuple[ProviderIA, ...]:
    """A cadeia inteira de novo, somando aos cortes que existem (D-298). Sem `ias`, com as
    que o canal escolheu para a análise (RN-89); devolve quais."""
    plano = registro_da_cadeia.plano_de_agora()
    if ias:
        plano = replace(plano, analise=ias)
    anterior = await registro_da_cadeia.ler_da_live(projeto_id)
    nova = dominio.pedir_de_novo(anterior, usar_diarizacao=usar_diarizacao, plano=plano)
    await _disparar_a_pedido(projeto_id, nova)
    return plano.analise


async def repetir(projeto_id: str) -> None:
    """Roda de novo só o que faltou; a IA que já respondeu não é chamada."""
    cadeia = await registro_da_cadeia.ler_da_live(projeto_id)
    if cadeia is None or not (cadeia.falhas or cadeia.aberta):
        raise PedidoInvalido("Não há nada da análise desta live para repetir.")
    cadeia.repetir()
    await _disparar_a_pedido(projeto_id, cadeia)


async def continuar(projeto_id: str) -> bool:
    """Segue a cadeia que a live pediu, se houver; a live que não pediu fica como está."""
    cadeia = await registro_da_cadeia.ler_da_live(projeto_id)
    return cadeia is not None and cadeia.aberta and _disparar(projeto_id)


async def executar(projeto_id: str) -> None:
    """A cadeia, para quem já tem a própria tarefa de fundo (o "Reiniciar" da live)."""
    if projeto_id in _em_curso:
        return
    _em_curso[projeto_id] = Andamento()
    try:
        await _rodar(projeto_id)
    finally:
        _em_curso.pop(projeto_id, None)


async def _disparar_a_pedido(projeto_id: str, cadeia: Cadeia) -> None:
    # Toma o lugar antes da primeira espera: dois cliques não passam juntos.
    recusar_se_ha_analise(projeto_id)
    _em_curso[projeto_id] = Andamento()
    try:
        await _gravar_o_pedido(projeto_id, cadeia)
    except BaseException:
        _em_curso.pop(projeto_id, None)
        raise
    _agendar(projeto_id)


async def _gravar_o_pedido(projeto_id: str, cadeia: Cadeia) -> None:
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await live_a_analisar(db, projeto_id)
        if projeto is None:
            raise NaoEncontrado("Projeto não encontrado")
        if projeto.status == StatusProjeto.ANALISANDO:
            raise PedidoInvalido(_JA_EM_CURSO)
        if projeto.status not in _PARADA or not tem_transcricao_gravada(projeto.transcricao_raw):
            raise PedidoInvalido(
                "Esta live ainda não tem transcrição gravada. Use 'Refazer transcrição' "
                "e então rode a análise."
            )
        projeto.cadeia_da_analise = dominio.gravar(cadeia)
        projeto.erro_msg = ""
        if projeto.status == StatusProjeto.ERRO:
            mudar_projeto(projeto, StatusProjeto.PRONTO, origem="cadeia")


def _disparar(projeto_id: str) -> bool:
    if projeto_id in _em_curso:
        return False
    _em_curso[projeto_id] = Andamento()
    _agendar(projeto_id)
    return True


def _agendar(projeto_id: str) -> None:
    tarefa = fire_and_forget(_rodar(projeto_id), name=f"{NOME_DA_CADEIA}{projeto_id[:8]}")
    # No callback, e não num `finally`: cancelada antes de começar, a tarefa não passa por ele.
    tarefa.add_done_callback(lambda _t: _em_curso.pop(projeto_id, None))


async def _rodar(projeto_id: str) -> None:
    vez = _vez.obter()
    if vez.locked():
        _em_curso[projeto_id].etapa = AGUARDANDO
    try:
        # A cadeia que segue sozinha (a transcrição refeita, o boot) não tem a quem recusar:
        # espera o botão responder, e a IA dele já sai da conta.
        await pedidos_por_fora.esperar_as_analises(projeto_id)
        async with vez:
            await _analisar(projeto_id)
        # Fora da vez: com uma IA suspensa os trechos esperam o "Retomar" (RN-52), e a
        # próxima live não pode ficar presa atrás deles.
        await como_lote(_gerar_os_trechos(projeto_id))
        # Fora do lote: com uma IA suspensa, a outra faz o mapa em vez de esperar.
        await _separar_os_assuntos(projeto_id)
    except asyncio.CancelledError:
        # Fechar o app também cancela, e aí a cadeia fica aberta para o próximo boot.
        if not encerramento.em_andamento():
            await concluir_apesar_de_cancelar(_registrar_cancelamento(projeto_id))
        raise


async def _analisar(projeto_id: str) -> None:
    cortes = await _ler_cortes(projeto_id, com_riscados=True)
    cadeia = await registro_da_cadeia.alterar(projeto_id, lambda c: c.comecar(cortes))
    if cadeia is None:
        return
    for ia in cadeia.a_analisar:
        _em_curso[projeto_id].etapa = ia
        await _analisar_com(projeto_id, ia, cadeia)
    await _marcar_erro_se_ninguem_analisou(projeto_id)


async def _analisar_com(projeto_id: str, ia: ProviderIA, cadeia: Cadeia) -> None:
    async def analisar(com: ProviderIA) -> dict:
        return await AnaliseService.analisar_via_claude(
            projeto_id,
            encadear_transcricao=False,
            usar_diarizacao=cadeia.usar_diarizacao,
            provider=com,
        )

    quem = ia
    try:
        if len(cadeia.plano.analise) == 1:
            _, quem = await ia_por_etapa.atender_sozinho(ia_por_etapa.Etapa.ANALISE, ia, analisar)
        else:
            await analisar(ia)  # Com as duas, a outra já tem a sua vez: sem troca (RN-90).
    except Exception as erro:  # noqa: BLE001 — uma IA que falha não impede a outra
        logger.warning("[Cadeia] %s falhou na live %s: %s", ia, projeto_id[:8], erro)
        motivo = str(erro) or type(erro).__name__
        await registro_da_cadeia.alterar(projeto_id, lambda c: c.falhar(ia, motivo))
        return
    await registro_da_cadeia.alterar(
        projeto_id, lambda c: c.concluir(ia) if quem == ia else c.trocar(ia, quem)
    )


async def _marcar_erro_se_ninguem_analisou(projeto_id: str) -> None:
    """Nenhuma IA respondeu e a live nunca foi analisada: vai para `erro`, onde a
    Biblioteca mostra o motivo e oferece o "Reiniciar". A já analisada fica como está."""
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await db.get(Projeto, projeto_id)
        cadeia = dominio.ler(projeto.cadeia_da_analise) if projeto else None
        if projeto is None or cadeia is None or projeto.status != StatusProjeto.PRONTO:
            return
        if motivo := cadeia.motivo_das_falhas():
            mudar_projeto(projeto, StatusProjeto.ERRO, origem="cadeia")
            projeto.erro_msg = motivo


async def _gerar_os_trechos(projeto_id: str) -> None:
    passo = _em_curso[projeto_id]
    passo.etapa = TRECHOS
    falhas: dict[str, str] = {}
    # Relê a cada volta: o operador pode riscar um corte, ou gerar os trechos dele, no meio.
    while pendentes := await _a_gerar_agora(projeto_id, falhas):
        passo.trechos_total = passo.trechos_feitos + len(falhas) + len(pendentes)
        corte, ia = pendentes[0]
        if await pedidos_por_fora.esperar_os_trechos_do_corte(corte.id):
            continue  # O editor os gerava: relê, que o corte pode já não precisar.
        try:
            await _gerar_os_trechos_do_corte(projeto_id, corte.id, ia)
            passo.trechos_feitos += 1
        except Exception as erro:  # noqa: BLE001 — um corte que falha não para os outros
            logger.warning("[Cadeia] trechos do corte %s falharam: %s", corte.id[:8], erro)
            falhas[corte.id] = str(erro) or type(erro).__name__
        await asyncio.sleep(FOLGA_ENTRE_CORTES_SEG)

    def encerrar(cadeia: Cadeia) -> None:
        cadeia.falta_trechos = bool(falhas)
        if falhas:
            # Só a causa: quantos cortes ainda faltam se conta ao mostrar.
            cadeia.falhar(TRECHOS, list(falhas.values())[-1])

    await registro_da_cadeia.alterar(projeto_id, encerrar)


async def _separar_os_assuntos(projeto_id: str) -> None:
    """RN-75: o mapa vem por último, e a falha dele não toca em corte nem em trecho."""
    cadeia = await registro_da_cadeia.ler_da_live(projeto_id)
    if cadeia is None or not cadeia.vai_separar_assuntos:
        return
    _em_curso[projeto_id].etapa = ASSUNTOS
    # O pedido do editor pode ter saído antes de a cadeia começar.
    await esperar_as_tarefas(f"{NOME_DOS_ASSUNTOS}{projeto_id[:8]}")
    try:
        await assuntos_da_live.gerar(projeto_id, cadeia.ias_dos_assuntos)
    except Exception as erro:  # noqa: BLE001 — ver a docstring
        logger.warning("[Cadeia] sem o mapa de assuntos da live %s: %s", projeto_id[:8], erro)
        motivo = str(erro) or type(erro).__name__
        await registro_da_cadeia.alterar(projeto_id, lambda c: c.falhar(ASSUNTOS, motivo))


async def _gerar_os_trechos_do_corte(projeto_id: str, corte_id: str, ia: ProviderIA) -> None:
    # A `trechos-expert` lê a transcrição do corte, que o corte recém-criado ainda não tem.
    await CorteService.sincronizar_transcricao_corte(corte_id)
    await ia_por_etapa.atender_sozinho(
        ia_por_etapa.Etapa.TRECHOS, ia, partial(CorteService.gerar_trechos_via_claude, corte_id)
    )
    atual = next((c for c in await _ler_cortes(projeto_id) if c.id == corte_id), None)
    if atual is not None:
        await registro_da_cadeia.alterar(projeto_id, lambda c: c.resolver(atual))


async def _a_gerar_agora(
    projeto_id: str, falhas: dict[str, str]
) -> list[tuple[CorteDaCadeia, ProviderIA]]:
    # Primeiro termina quem já está gerando nesta live: o corte atendido sai da conta.
    await esperar_os_trechos_pedidos_por_fora(projeto_id)
    return await _cortes_sem_trechos(projeto_id, exceto=falhas)


async def _cortes_sem_trechos(
    projeto_id: str, *, exceto: dict[str, str]
) -> list[tuple[CorteDaCadeia, ProviderIA]]:
    cadeia = await registro_da_cadeia.ler_da_live(projeto_id)
    if cadeia is None:
        return []
    return [
        (corte, cadeia.ia_dos_trechos(corte))
        for corte in await _ler_cortes(projeto_id)
        if corte.id not in exceto and cadeia.pede_trechos(corte)
    ]


async def _ler_cortes(projeto_id: str, *, com_riscados: bool = False) -> list[CorteDaCadeia]:
    """Os cortes propostos por IA, na ordem da live. O riscado não ganha trechos (RN-05),
    mas entra na foto do começo: trazido de volta no meio, não é um corte novo."""
    fora = [] if com_riscados else [Corte.status != StatusCorte.REJEITADO]
    async with AsyncSessionLocal() as db:
        linhas = await db.execute(
            select(
                Corte.id,
                CorteSnapshot.origem_analise,
                CorteSnapshot.inicio_seg,
                CorteSnapshot.fim_seg,
                Corte.trechos_geracoes,
            )
            .join(CorteSnapshot, CorteSnapshot.corte_id == Corte.id)
            .where(Corte.projeto_id == projeto_id, *fora)
            .order_by(Corte.numero)
        )
        return [
            CorteDaCadeia(
                corte_id, tuple(origem.split(SEPARADOR_DE_MODELOS)), inicio, fim, geracoes or 0
            )
            for corte_id, origem, inicio, fim, geracoes in linhas.all()
        ]


async def _registrar_cancelamento(projeto_id: str) -> None:
    """O operador mandou parar: nada volta sozinho, e o "Repetir" retoma o que faltou."""

    def parar(cadeia: Cadeia) -> None:
        for etapa in [*cadeia.a_analisar, *cadeia.outras_a_fazer]:
            cadeia.falhar(etapa, INTERROMPIDA)

    await registro_da_cadeia.alterar(projeto_id, parar)
    async with AsyncSessionLocal() as db, db.begin():
        projeto = await db.get(Projeto, projeto_id)
        if projeto is not None:
            soltar_de_analisando(projeto)


def soltar_de_analisando(projeto: Projeto) -> None:
    """A análise morreu no meio: a live volta ao status que os cortes dela dizem."""
    if projeto.status == StatusProjeto.ANALISANDO:
        ja_analisada = projeto.ultima_analise_em is not None
        volta = StatusProjeto.ANALISADO if ja_analisada else StatusProjeto.PRONTO
        mudar_projeto(projeto, volta, origem="cadeia: analise interrompida")


registro_da_cadeia.ligar_executor(continuar)
