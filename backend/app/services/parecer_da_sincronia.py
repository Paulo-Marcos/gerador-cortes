"""O parecer da sincronia de todo bruto pronto, e a medição dele a pedido (RN-56).

Ler não mede nada: o parecer sai do registro do bruto e da medida da live, e por isso vale
também para o bruto antigo. Medir o próprio vídeo é um gesto do operador: são minutos de
processador, e na maioria dos cortes a medida da live já responde.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.core.logging import operational_error, operational_info
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.projeto.conferencia_do_bruto import Conferencia, Situacao
from app.domain.projeto.parecer_da_sincronia import (
    Base,
    RegistroDoBruto,
    concluir_a_base,
    obter_o_maior_atraso,
)
from app.infrastructure import trechos_do_bruto
from app.infrastructure.ffmpeg_runner import probe_duracao
from app.models import Corte, Projeto
from app.services import conferencia_do_bruto
from app.services.bruto_defasado import sincronia_ficou_para_tras
from app.services.fala_do_bruto import bruto_em_disco, ler_fala
from app.services.sincronia_do_bruto import listar_correcao_da_webcam
from app.services.sincronia_por_parte import _ler_medida
from app.services.tasks import fire_and_forget
from sqlalchemy.ext.asyncio import AsyncSession

# (corte, bruto) em medição agora, como em `conferencia_do_bruto`: fechar o app no meio a perde.
_em_voo: set[tuple[str, str]] = set()


async def obter_parecer(corte_id: str) -> dict[str, Any] | None:
    """O que o app concluiu da sincronia deste bruto; `None` sem bruto no disco."""
    async with AsyncSessionLocal() as db:
        corte, projeto = await _obter_corte(db, corte_id)
        bruto = bruto_em_disco(corte.arquivo_clip_path, corte.projeto_id)
        if bruto is None:
            return None
        parecer = _montar(corte, projeto, bruto)
        if parecer["trecho_seg"] is None:
            parecer["trecho_seg"] = _achar_a_fala_mais_longa(await ler_fala(db, corte))
    trechos = trechos_do_bruto.ler_trechos(bruto) or []
    na_live = conferencia_do_bruto._achar_na_live(
        parecer["trecho_seg"], trechos, corte.duracao_clip_seg
    )
    return {**parecer, "trecho_na_live_seg": na_live}


async def medir_o_bruto(corte_id: str) -> dict[str, Any] | None:
    """O operador pediu para medir este bruto: roda em segundo plano, e a tela acompanha."""
    async with AsyncSessionLocal() as db, db.begin():
        corte, projeto = await _obter_corte(db, corte_id)
        bruto = bruto_em_disco(corte.arquivo_clip_path, corte.projeto_id)
        if bruto is None:
            raise PedidoInvalido("O bruto deste corte não está mais no disco. Regere o bruto.")
        parecer = _montar(corte, projeto, bruto)
        em_voo = (corte_id, bruto.name)
        # O segundo clique, ou a tela que ainda mostrava o botão: a resposta já existe.
        medir = parecer["pode_medir"]
        da_correcao = parecer["base"] == Base.CORRIGIDO and parecer["medicao"] is not None
        if medir and not da_correcao:
            _em_voo.add(em_voo)
            corte.medicao_do_bruto = _gravar(bruto.name, Conferencia(Situacao.CONFERINDO))
    if medir and da_correcao:
        await conferencia_do_bruto.conferir_de_novo(corte_id)
    elif medir:
        fire_and_forget(_medir_e_soltar(corte, projeto, bruto), name=f"medir-{corte_id[:8]}")
    return await obter_parecer(corte_id)


async def _obter_corte(db: AsyncSession, corte_id: str) -> tuple[Corte, Projeto]:
    corte = await db.get(Corte, corte_id)
    projeto = await db.get(Projeto, corte.projeto_id) if corte else None
    if corte is None or projeto is None:
        raise NaoEncontrado("Corte não encontrado")
    return corte, projeto


def _montar(corte: Corte, projeto: Projeto, bruto: Path) -> dict[str, Any]:
    registro = _ler_registro(corte, projeto, bruto)
    trechos = trechos_do_bruto.ler_trechos(bruto) or [(corte.inicio_seg, corte.fim_seg)]
    medida = None if registro.montado else _ler_medida(projeto)
    webcam = medida["camadas"]["webcam"] if medida else None
    medido_ms = obter_o_maior_atraso(webcam, trechos)
    corrige_ms = _obter_o_que_o_proximo_corrige(medida, trechos)
    base = concluir_a_base(registro, webcam, medido_ms=medido_ms, corrige_ms=corrige_ms)
    atraso_ms = {
        Base.CORRIGIDO: max(registro.webcam_ms, key=abs, default=0),
        Base.MONTADO: _obter_o_atraso_da_montagem(projeto, trechos),
        Base.ANTIGO: corrige_ms,
        Base.SEM_A_CORRECAO: corrige_ms,
        Base.NAO_MEXEU: medido_ms,
    }.get(base, 0)
    medicao = _ler_medicao(corte, bruto, base)
    return {
        "base": base,
        "atraso_ms": atraso_ms,
        "medicao": medicao,
        "trecho_seg": medicao.pop("trecho_seg") if medicao else None,
        # No vídeo montado cada passagem tem a câmera num lugar, e a medida supõe um só.
        "pode_medir": base not in (Base.MONTADO, Base.A_MAO_PENDENTE)
        and (medicao is None or medicao["interrompida"]),
    }


def _ler_registro(corte: Corte, projeto: Projeto, bruto: Path) -> RegistroDoBruto:
    aplicada = trechos_do_bruto.ler_sincronia(bruto)
    ajuste = trechos_do_bruto.ler_audio_offset_ms(bruto)
    ajuste_ms = corte.audio_offset_ms if ajuste is None else ajuste
    return RegistroDoBruto(
        a_mao=bool(ajuste_ms or (aplicada and aplicada.partes)),
        a_mao_mudou_depois=sincronia_ficou_para_tras(corte, bruto),
        webcam_ms=(aplicada.webcam_ms if aplicada else None) or [],
        webcam_corrigida=bool(aplicada and aplicada.webcam),
        tem_registro=aplicada is not None,
        montado=projeto.video_montado is not None,
    )


def _obter_o_que_o_proximo_corrige(
    medida: dict[str, Any] | None, trechos: list[tuple[float, float]]
) -> int:
    if medida is None:
        return 0
    por_trecho = listar_correcao_da_webcam(medida, trechos)
    return max((p.atraso_ms for do_trecho in por_trecho for p in do_trecho), key=abs, default=0)


def _obter_o_atraso_da_montagem(projeto: Projeto, trechos: list[tuple[float, float]]) -> int:
    atrasadas = projeto.video_montado.webcam_atrasada if projeto.video_montado else []
    nos_trechos = (
        ms for de, ate, ms in atrasadas if any(de < fim and ate > ini for ini, fim in trechos)
    )
    return max(nos_trechos, key=abs, default=0)


def _ler_medicao(corte: Corte, bruto: Path, base: Base) -> dict[str, Any] | None:
    """A medição deste bruto: a que segue a correção sozinha ou a que o operador pediu."""
    da_correcao = conferencia_do_bruto.descrever(corte) if base == Base.CORRIGIDO else None
    medida = da_correcao or _ler_a_pedida(corte, bruto)
    if medida is None:
        return None
    return {k: medida[k] for k in ("situacao", "sobra_ms", "interrompida", "trecho_seg")}


def _ler_a_pedida(corte: Corte, bruto: Path) -> dict[str, Any] | None:
    gravada = json.loads(corte.medicao_do_bruto or "null")
    if gravada is None or gravada["bruto"] != bruto.name:
        return None
    if gravada["situacao"] == Situacao.CONFERINDO and (corte.id, bruto.name) not in _em_voo:
        gravada |= {"situacao": Situacao.NAO_DEU, "interrompida": True}
    return gravada


def _gravar(
    bruto: str,
    conferencia: Conferencia,
    trecho_seg: float | None = None,
    *,
    interrompida: bool = False,
) -> str:
    return json.dumps(
        {
            "bruto": bruto,
            "situacao": conferencia.situacao,
            "sobra_ms": conferencia.sobra_ms,
            "trecho_seg": trecho_seg,
            "interrompida": interrompida,
        }
    )


async def _medir_e_soltar(corte: Corte, projeto: Projeto, bruto: Path) -> None:
    try:
        await _medir(corte, projeto, bruto)
    finally:
        _em_voo.discard((corte.id, bruto.name))


async def _medir(corte: Corte, projeto: Projeto, bruto: Path) -> None:
    trecho_seg = None
    interrompida = False
    try:
        duracao = corte.duracao_clip_seg or await probe_duracao(bruto) or 0.0
        conferencia, trecho_seg = await conferencia_do_bruto.medir_pedacos(
            bruto, corte, projeto, [(0.0, duracao)]
        )
    except Exception as exc:  # noqa: BLE001 — o bruto está pronto; só não se sabe se ficou bom
        operational_error("SINCRONIA", f"corte {corte.id[:8]}: bruto sem medição: {exc}")
        conferencia = Conferencia(Situacao.NAO_DEU)
        interrompida = True
    async with AsyncSessionLocal() as db, db.begin():
        agora = await db.get(Corte, corte.id)
        # Refeito enquanto se media: esta medição é do bruto anterior.
        if agora is None or Path(agora.arquivo_clip_path or "").name != bruto.name:
            return
        agora.medicao_do_bruto = _gravar(
            bruto.name, conferencia, trecho_seg, interrompida=interrompida
        )
    operational_info(
        "SINCRONIA",
        f"corte {corte.id[:8]}: medido a pedido, {conferencia.situacao} "
        f"(sobra {conferencia.sobra_ms:+d} ms)",
    )


def _achar_a_fala_mais_longa(falas: list[dict[str, Any]]) -> float:
    """Onde tocar quando ninguém mediu a boca: ao menos há voz ali."""
    tempos = [(float(f.get("start", 0)), float(f.get("end", 0))) for f in falas]
    return max(tempos, key=lambda t: t[1] - t[0], default=(0.0, 0.0))[0]
