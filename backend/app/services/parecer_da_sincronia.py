"""O parecer da sincronia de todo bruto pronto, e a medição dele (RN-56).

Ler não mede nada: o parecer sai do registro do bruto e da medida da live, e por isso vale
também para o bruto antigo. O bruto novo se mede sozinho, em segundo plano. O antigo espera o
operador pedir: medir todos de uma vez, na atualização do app, prenderia a máquina.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.core.logging import operational_error, operational_info
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.corte.sincronia_por_parte import recortar_nos_trechos
from app.domain.projeto.conferencia_do_bruto import JANELAS_MINIMAS, Conferencia, Situacao
from app.domain.projeto.parecer_da_sincronia import (
    Base,
    RegistroDoBruto,
    concluir_a_base,
    explicar_a_falta_de_sinal,
    obter_o_maior_atraso,
)
from app.domain.projeto.sincronia_da_live import DURACAO_DA_JANELA_SEG
from app.infrastructure import trechos_do_bruto
from app.infrastructure.ffmpeg_runner import probe_duracao
from app.models import Corte, Projeto
from app.services import conferencia_do_bruto
from app.services.conferencia_do_bruto import MedicaoDosPedacos
from app.services.fala_do_bruto import bruto_em_disco, ler_fala
from app.services.sincronia_da_live import ler_medida, obter_layout_da_live, webcam_da_live_mudou
from app.services.sincronia_do_bruto import (
    ler_partes_do_corte,
    listar_correcao_da_webcam,
    listar_onde_a_automatica_vale,
    obter_recortes_das_camadas,
    sincronia_ficou_para_tras,
)
from app.services.tasks import fire_and_forget
from sqlalchemy.ext.asyncio import AsyncSession

# (corte, bruto) em medição agora, como em `conferencia_do_bruto`: fechar o app no meio a perde.
_em_voo: set[tuple[str, str]] = set()
# Menos janelas do que a conta pede: medir daria sempre "não deu".
_MINIMO_PARA_MEDIR_SEG = JANELAS_MINIMAS * DURACAO_DA_JANELA_SEG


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
        falta = await _explicar_o_sem_sinal(corte, projeto, bruto, parecer["base"])
    trechos = trechos_do_bruto.ler_trechos(bruto) or []
    na_live = conferencia_do_bruto._achar_na_live(
        parecer["trecho_seg"], trechos, corte.duracao_clip_seg
    )
    return {**parecer, "trecho_na_live_seg": na_live, "falta_de_sinal": falta}


async def _explicar_o_sem_sinal(
    corte: Corte, projeto: Projeto, bruto: Path, base: Base
) -> dict[str, Any] | None:
    """Por que a live ficou sem sinal, com os números, e se a webcam está noutro lugar agora."""
    medida = ler_medida(projeto)
    if base != Base.SEM_SINAL or medida is None:
        return None
    webcam = medida["camadas"]["webcam"]
    na_live = obter_layout_da_live(projeto)["compartilhada"]["crop_facecam"]
    no_corte = obter_recortes_das_camadas(corte, projeto)["webcam"]
    return {
        "motivo": explicar_a_falta_de_sinal(webcam),
        "janelas_com_rosto": webcam["janelas_com_rosto"],
        "janelas_medidas": webcam["janelas_medidas"],
        "webcam_da_live_mudou": await webcam_da_live_mudou(projeto, medida, bruto),
        # A live é medida no lugar da live; medir o bruto usa o deste corte.
        "corte_tem_outro_lugar": no_corte != na_live,
    }


async def medir_o_bruto_novo(corte: Corte, bruto: Path) -> None:
    """Com o bruto novo já no corte: confere o que o app corrigiu; sem correção, mede o bruto.

    Só agenda, e a falha aqui não derruba o bruto, que já está pronto.
    """
    await conferencia_do_bruto.conferir_o_bruto(corte, bruto)
    try:
        if _estimar_a_duracao(corte, bruto) < _MINIMO_PARA_MEDIR_SEG:
            return
        async with AsyncSessionLocal() as db:
            gravado, projeto = await _obter_corte(db, corte.id)
            parecer = _montar(gravado, projeto, bruto)
        # O corrigido tem a conferência dele.
        if parecer["pode_medir"] and parecer["base"] != Base.CORRIGIDO:
            await _comecar_a_medir(gravado, projeto, bruto)
    except Exception as exc:  # noqa: BLE001 — o bruto já está pronto e gravado
        operational_error("SINCRONIA", f"bruto {bruto.name} sem medição: {exc}")


def _estimar_a_duracao(corte: Corte, bruto: Path) -> float:
    trechos = trechos_do_bruto.ler_trechos(bruto) or []
    return corte.duracao_clip_seg or sum(fim - inicio for inicio, fim in trechos)


async def medir_o_bruto(corte_id: str) -> dict[str, Any] | None:
    """O operador pediu para medir este bruto: roda em segundo plano, e a tela acompanha."""
    async with AsyncSessionLocal() as db:
        corte, projeto = await _obter_corte(db, corte_id)
        bruto = bruto_em_disco(corte.arquivo_clip_path, corte.projeto_id)
        if bruto is None:
            raise PedidoInvalido("O bruto deste corte não está mais no disco. Regere o bruto.")
        parecer = _montar(corte, projeto, bruto)
    if parecer["pode_medir"] and _ler_a_da_correcao(corte, parecer["base"]):
        await conferencia_do_bruto.conferir_de_novo(corte_id)
    elif parecer["pode_medir"]:
        await _comecar_a_medir(corte, projeto, bruto)
    return await obter_parecer(corte_id)


async def _comecar_a_medir(corte: Corte, projeto: Projeto, bruto: Path) -> None:
    em_voo = (corte.id, bruto.name)
    # O segundo clique, ou a tela que ainda mostrava o botão: a medição já está em curso.
    if em_voo in _em_voo:
        return
    _em_voo.add(em_voo)
    try:
        webcam = obter_recortes_das_camadas(corte, projeto)["webcam"]
        medindo = MedicaoDosPedacos(Conferencia(Situacao.CONFERINDO), None, 0, 0)
        async with AsyncSessionLocal() as db, db.begin():
            gravado = await db.get_one(Corte, corte.id)
            gravado.medicao_do_bruto = _gravar(bruto, webcam, medindo)
    except BaseException:
        # Sem gravar não há medição: a marca presa faria o próximo pedido não fazer nada.
        _em_voo.discard(em_voo)
        raise
    fire_and_forget(_medir_e_soltar(corte, projeto, bruto), name=f"medir-{corte.id[:8]}")


async def _obter_corte(db: AsyncSession, corte_id: str) -> tuple[Corte, Projeto]:
    corte = await db.get(Corte, corte_id)
    projeto = await db.get(Projeto, corte.projeto_id) if corte else None
    if corte is None or projeto is None:
        raise NaoEncontrado("Corte não encontrado")
    return corte, projeto


def _montar(corte: Corte, projeto: Projeto, bruto: Path) -> dict[str, Any]:
    trechos = trechos_do_bruto.ler_trechos(bruto) or [(corte.inicio_seg, corte.fim_seg)]
    registro = _ler_registro(corte, projeto, bruto, trechos)
    medida = None if registro.montado else ler_medida(projeto)
    webcam = medida["camadas"]["webcam"] if medida else None
    medido_ms = obter_o_maior_atraso(webcam, trechos)
    corrige_ms = _obter_o_que_o_proximo_corrige(corte, medida, trechos)
    base = concluir_a_base(registro, webcam, medido_ms=medido_ms, corrige_ms=corrige_ms)
    atraso_ms = {
        Base.CORRIGIDO: max(registro.webcam_ms, key=abs, default=0),
        Base.MONTADO: _obter_o_atraso_da_montagem(projeto, trechos),
        Base.ANTIGO: corrige_ms,
        Base.SEM_A_CORRECAO: corrige_ms,
        Base.NAO_MEXEU: medido_ms,
    }.get(base, 0)
    medicao = _ler_medicao(corte, projeto, bruto, base)
    curto = 0 < (corte.duracao_clip_seg or 0) < _MINIMO_PARA_MEDIR_SEG
    mede = base not in (Base.MONTADO, Base.A_MAO_PENDENTE)
    return {
        "base": base,
        "atraso_ms": atraso_ms,
        "medicao": medicao,
        "trecho_seg": medicao.pop("trecho_seg") if medicao else None,
        # No vídeo montado cada passagem tem a câmera num lugar, e a medida supõe um só.
        "pode_medir": mede and not curto and (medicao is None or medicao["interrompida"]),
        "curto_para_medir": mede and curto and medicao is None,
    }


def _ler_registro(
    corte: Corte, projeto: Projeto, bruto: Path, trechos: list[tuple[float, float]]
) -> RegistroDoBruto:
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
        deixou_como_esta=any(
            p.alvo != "tela" for p in recortar_nos_trechos(ler_partes_do_corte(corte), trechos)
        ),
    )


def _obter_o_que_o_proximo_corrige(
    corte: Corte, medida: dict[str, Any] | None, trechos: list[tuple[float, float]]
) -> int:
    """O maior atraso que regerar corrigiria sozinho: a parte à mão vence no intervalo dela."""
    if medida is None:
        return 0
    automatica = listar_correcao_da_webcam(medida, trechos)
    vale = listar_onde_a_automatica_vale(automatica, ler_partes_do_corte(corte))
    return max((p.atraso_ms for p in vale), key=abs, default=0)


def _obter_o_atraso_da_montagem(projeto: Projeto, trechos: list[tuple[float, float]]) -> int:
    atrasadas = projeto.video_montado.webcam_atrasada if projeto.video_montado else []
    nos_trechos = (
        ms for de, ate, ms in atrasadas if any(de < fim and ate > ini for ini, fim in trechos)
    )
    return max(nos_trechos, key=abs, default=0)


def _ler_medicao(corte: Corte, projeto: Projeto, bruto: Path, base: Base) -> dict[str, Any] | None:
    """A medição deste bruto: a que segue a correção ou a do bruto que o app não corrigiu."""
    medida = _ler_a_da_correcao(corte, base) or _ler_a_do_bruto(corte, projeto, bruto)
    if medida is None:
        return None
    campos = ("situacao", "sobra_ms", "interrompida", "trecho_seg")
    contagem = {k: medida.get(k) for k in ("janelas_com_rosto", "janelas_medidas")}
    return {k: medida[k] for k in campos} | contagem


def _ler_a_da_correcao(corte: Corte, base: Base) -> dict[str, Any] | None:
    """A conferência que segue a correção; o bruto antigo pode ter saído corrigido sem ela."""
    return conferencia_do_bruto.descrever(corte) if base == Base.CORRIGIDO else None


def _ler_a_do_bruto(corte: Corte, projeto: Projeto, bruto: Path) -> dict[str, Any] | None:
    gravada = json.loads(corte.medicao_do_bruto or "null")
    if gravada is None or gravada["bruto"] != bruto.name:
        return None
    if gravada["situacao"] == Situacao.CONFERINDO and (corte.id, bruto.name) not in _em_voo:
        gravada |= {"situacao": Situacao.NAO_DEU, "interrompida": True}
    # Não deu com a webcam noutro lugar: no de agora, medir pode dar certo.
    mudou = gravada["webcam"] != obter_recortes_das_camadas(corte, projeto)["webcam"]
    return None if mudou and gravada["situacao"] == Situacao.NAO_DEU else gravada


def _gravar(
    bruto: Path,
    webcam: dict[str, Any],
    medicao: MedicaoDosPedacos,
    *,
    interrompida: bool = False,
) -> str:
    return json.dumps(
        {
            "bruto": bruto.name,
            "webcam": webcam,
            "situacao": medicao.conferencia.situacao,
            "sobra_ms": medicao.conferencia.sobra_ms,
            "trecho_seg": medicao.trecho_seg,
            "janelas_com_rosto": medicao.janelas_com_rosto,
            "janelas_medidas": medicao.janelas_medidas,
            "interrompida": interrompida,
        }
    )


async def _medir_e_soltar(corte: Corte, projeto: Projeto, bruto: Path) -> None:
    try:
        await _medir(corte, projeto, bruto)
    finally:
        _em_voo.discard((corte.id, bruto.name))


async def _medir(corte: Corte, projeto: Projeto, bruto: Path) -> None:
    webcam = obter_recortes_das_camadas(corte, projeto)["webcam"]
    interrompida = False
    try:
        duracao = corte.duracao_clip_seg or await probe_duracao(bruto) or 0.0
        medicao = await conferencia_do_bruto.medir_pedacos(bruto, corte, projeto, [(0.0, duracao)])
    except Exception as exc:  # noqa: BLE001 — o bruto está pronto; só não se sabe se ficou bom
        operational_error("SINCRONIA", f"corte {corte.id[:8]}: bruto sem medição: {exc}")
        medicao = MedicaoDosPedacos(Conferencia(Situacao.NAO_DEU), None, 0, 0)
        interrompida = True
    async with AsyncSessionLocal() as db, db.begin():
        agora = await db.get(Corte, corte.id)
        # Refeito enquanto se media: esta medição é do bruto anterior.
        if agora is None or Path(agora.arquivo_clip_path or "").name != bruto.name:
            return
        agora.medicao_do_bruto = _gravar(bruto, webcam, medicao, interrompida=interrompida)
    operational_info(
        "SINCRONIA",
        f"corte {corte.id[:8]}: bruto medido, {medicao.conferencia.situacao} "
        f"(sobra {medicao.conferencia.sobra_ms:+d} ms)",
    )


def _achar_a_fala_mais_longa(falas: list[dict[str, Any]]) -> float:
    """Onde tocar quando ninguém mediu a boca: ao menos há voz ali."""
    tempos = [(float(f.get("start", 0)), float(f.get("end", 0))) for f in falas]
    return max(tempos, key=lambda t: t[1] - t[0], default=(0.0, 0.0))[0]
