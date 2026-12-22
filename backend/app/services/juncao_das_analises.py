"""RN-53: grava a sugestão da segunda IA dentro do corte que a primeira criou (#568).

A regra mora em `domain/corte/juncao_das_analises.py`. Aqui ficam o banco e o que
só o processo sabe: se há geração em curso no corte.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from app.domain.compartilhado.time_convert import seg_to_hms
from app.domain.corte import juncao_das_analises as regra
from app.domain.corte.juncao_cortes import juntar_desvios
from app.models import Corte, CorteSnapshot, Short
from app.services import cenas_em_geracao, metadados_em_geracao
from app.services.corte import CorteService
from app.services.export import ExportService
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# O valor com que cada coluna do corte nasce; função (datas) não é comparável e fica None.
_PADROES = {
    coluna.name: coluna.default.arg
    if coluna.default is not None and coluna.default.is_scalar
    else None
    for coluna in Corte.__table__.columns
}


@dataclass(frozen=True)
class Juncao:
    """O que aconteceu com as propostas: as posições das que entraram num corte
    existente, e os cortes que cresceram com isso (pedem transcrição e trechos)."""

    absorvidas: set[int] = field(default_factory=set)
    alargados: list[str] = field(default_factory=list)

    def restantes(self, cortes_data: list[dict]) -> list[dict]:
        """O que a IA propôs e não entrou em nenhum corte: segue como corte próprio."""
        return [c for i, c in enumerate(cortes_data) if i not in self.absorvidas]


async def juntar(
    db: AsyncSession, projeto_id: str, propostas: list[regra.Proposta], modelo: str
) -> Juncao:
    """Junta as propostas de `modelo` aos cortes da outra IA que ninguém mexeu.

    Grava na sessão recebida; quem chama faz o commit. Nada espera I/O longo entre a
    leitura dos cortes e a escrita, para a edição do operador não cair nesse intervalo.
    """
    com_shorts = set(
        (
            await db.execute(
                select(Short.corte_id).join(Corte).where(Corte.projeto_id == projeto_id)
            )
        ).scalars()
    )
    cortes = (await db.execute(select(Corte).where(Corte.projeto_id == projeto_id))).scalars()
    livres = [
        (corte, corte.snapshot, _proposta_do_corte(corte, corte.snapshot))
        for corte in cortes
        if corte.snapshot is not None
        and regra.aceita_o_modelo(corte.snapshot.origem_analise, modelo)
        and corte.id not in com_shorts
        and _ninguem_mexeu(corte, corte.snapshot)
    ]
    pares = regra.casar(propostas, [proposta for *_, proposta in livres])
    juncao = Juncao(absorvidas=set(pares))
    for nova, existente in pares.items():
        corte, snapshot, anterior = livres[existente]
        if _absorver(corte, snapshot, anterior, propostas[nova]):
            juncao.alargados.append(corte.id)
        logger.info("[Junção] corte %s recebeu a sugestão do %s", corte.id[:8], modelo)
    return juncao


async def sincronizar_os_juntados(juncao: Juncao) -> None:
    """Refaz a transcrição de cada corte que cresceu, que ainda é a do intervalo antigo.

    Falhar aqui não derruba a análise: os cortes já estão gravados, e o "Refazer
    transcrição" da live refaz esta etapa.
    """
    for corte_id in juncao.alargados:
        try:
            await CorteService.sincronizar_transcricao_corte(corte_id)
        except Exception:  # noqa: BLE001 — a análise paga não se perde por uma sincronia
            logger.exception("[Junção] transcrição do corte %s não foi refeita", corte_id[:8])


def _ninguem_mexeu(corte: Corte, snapshot: CorteSnapshot) -> bool:
    if corte.metadado is not None or _tem_geracao_em_curso(corte.id):
        return False
    colunas = {nome: getattr(corte, nome) for nome in _PADROES}
    foto = {c.name: getattr(snapshot, c.name) for c in CorteSnapshot.__table__.columns}
    return not regra.foi_mexido(colunas, foto, _PADROES)


def _tem_geracao_em_curso(corte_id: str) -> bool:
    """O bruto, as cenas e os metadados só deixam marca no banco quando terminam."""
    return (
        ExportService.get_tarefa_corte_status(corte_id) == "cortando"
        or cenas_em_geracao.recusa_ao_bruto(corte_id) is not None
        or metadados_em_geracao.esta_gerando(corte_id)
    )


def _proposta_do_corte(corte: Corte, snapshot: CorteSnapshot) -> regra.Proposta:
    return regra.Proposta(
        snapshot.origem_analise, corte.inicio_seg, corte.fim_seg, corte.titulo_proposto
    )


def _absorver(
    corte: Corte, snapshot: CorteSnapshot, anterior: regra.Proposta, nova: regra.Proposta
) -> bool:
    """Põe a proposta no corte: bordas, trechos e as duas sugestões. Diz se ele cresceu.

    O texto do corte (título, resumo, justificativa) fica como está. A foto da proposta
    acompanha: o que a telemetria mede é a mão do operador, e quem juntou foi o app.
    """
    inicio, fim = regra.unir(anterior, nova)
    cresceu = (inicio, fim) != (anterior.inicio_seg, anterior.fim_seg)
    desvios_do_corte = json.loads(corte.desvios or "[]")
    desvios_da_foto = json.loads(snapshot.desvios or "[]")
    for alvo, desvios in ((corte, desvios_do_corte), (snapshot, desvios_da_foto)):
        # Sem vão: os dois se sobrepõem, então não há trecho entre eles a remover.
        juntos = juntar_desvios(desvios, nova.desvios, fim_primeiro=0.0, inicio_segundo=0.0)
        alvo.desvios = json.dumps(juntos, ensure_ascii=False)
        if inicio != alvo.inicio_seg:
            alvo.inicio_seg, alvo.inicio_hms = inicio, seg_to_hms(inicio)
        if fim != alvo.fim_seg:
            alvo.fim_seg, alvo.fim_hms = fim, seg_to_hms(fim)
    sugestoes = regra.em_ordem(anterior, nova)
    corte.sugestoes_ia = json.dumps([s.como_sugestao() for s in sugestoes], ensure_ascii=False)
    snapshot.origem_analise = regra.SEPARADOR_DE_MODELOS.join(s.modelo for s in sugestoes)
    return cresceu
