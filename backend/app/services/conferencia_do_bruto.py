"""Confere o bruto que saiu com a webcam corrigida sozinha, e guarda o resultado (RN-56).

Roda em segundo plano depois do bruto: não segura a etapa nem derruba nada. O que fica no
corte (`Corte.conferencia_do_bruto`) é o que o app mediu, quanto aplicou, o que sobrou e, se
o operador acertar depois, o valor dele: é com esses quatro que se vê se o app é preciso.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, NamedTuple

from app.core.logging import operational_error, operational_info
from app.core.por_loop import PorLoop
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado
from app.domain.projeto.conferencia_do_bruto import (
    Conferencia,
    Situacao,
    achar_trecho_com_fala,
    avaliar,
    listar_janelas_do_bruto,
)
from app.domain.projeto.sincronia_da_live import converter_caixa_em_pixels
from app.infrastructure import trechos_do_bruto
from app.infrastructure.ffmpeg_runner import probe_resolucao
from app.infrastructure.trechos_do_bruto import SincroniaAplicada
from app.models import Corte, Projeto
from app.services.fala_do_bruto import bruto_em_disco
from app.services.sincronia_da_live import _medir_camadas
from app.services.sincronia_do_bruto import ler_partes_do_corte, obter_recortes_das_camadas
from app.services.tasks import fire_and_forget
from sqlalchemy.ext.asyncio import AsyncSession

# (corte, bruto) em conferência agora: o bruto refeito no meio abre a sua antes de a do outro acabar.
# Fechar o app no meio a perde: o "conferindo" gravado sem ninguém conferindo é "não deu", e não
# uma espera sem fim.
_em_voo: set[tuple[str, str]] = set()
# Um bruto de cada vez, corrigido ou não: num lote, as medições somadas disputariam a máquina
# com o render do bruto seguinte.
_vez_de_medir: PorLoop[asyncio.Semaphore] = PorLoop(lambda: asyncio.Semaphore(1))


class MedicaoDosPedacos(NamedTuple):
    conferencia: Conferencia
    trecho_seg: float | None  # onde a fala é mais clara
    janelas_com_rosto: int
    janelas_medidas: int


async def conferir_o_bruto(corte: Corte, bruto: Path) -> None:
    """Com o bruto novo já no corte: anota o que ele corrigiu e confere em segundo plano.

    Grava em sessão própria: a de quem gerou o bruto segue para a transcrição e as cenas, e uma
    falha aqui a deixaria quebrada.
    """
    # Marcada antes de gravar: a tela que perguntar logo depois já encontra a conferência.
    em_voo = (corte.id, bruto.name)
    _em_voo.add(em_voo)
    try:
        aplicada = trechos_do_bruto.ler_sincronia(bruto)
        async with AsyncSessionLocal() as db, db.begin():
            # O corte de quem gerou foi lido minutos antes, e a conferência do bruto anterior
            # pode ter acabado nesse meio-tempo.
            gravado = await db.get_one(Corte, corte.id)
            antes = _ler(gravado.conferencia_do_bruto)
            gravado.conferencia_do_bruto = _anotar(corte, antes, bruto, aplicada)
        confere = bool(aplicada and aplicada.webcam_ms)
    except Exception as exc:  # noqa: BLE001 — o bruto já está pronto e gravado
        operational_error("SINCRONIA", f"corte {em_voo[0][:8]}: bruto sem conferência: {exc}")
        confere = False
    if confere:
        fire_and_forget(_conferir_e_soltar(*em_voo), name=f"sincronia-bruto-{em_voo[0][:8]}")
    else:
        _em_voo.discard(em_voo)


def _anotar(
    corte: Corte, antes: dict[str, Any] | None, bruto: Path, aplicada: SincroniaAplicada | None
) -> str | None:
    a_mao = [p.atraso_ms for p in ler_partes_do_corte(corte)]
    if corte.audio_offset_ms:
        a_mao.append(int(corte.audio_offset_ms))
    a_mao_ms = max(a_mao, key=abs) if a_mao else None
    if aplicada and aplicada.webcam_ms:
        trechos = trechos_do_bruto.ler_trechos(bruto) or []
        anotado = {
            "bruto": bruto.name,
            "situacao": Situacao.CONFERINDO,
            # O valor cheio da medida da live: o que se mediu e o que se aplicou são o mesmo.
            "aplicado_ms": max(aplicada.webcam_ms, key=abs),
            "sobra_ms": 0,
            "trecho_seg": _listar_no_bruto(aplicada.webcam, trechos, corte.duracao_clip_seg)[0][0],
            "visto": False,
            "a_mao_ms": a_mao_ms,
            "interrompida": False,
        }
        return json.dumps(anotado)
    # O operador acertou por cima do que o app tinha feito: o valor dele fica ao lado do nosso.
    return json.dumps({**antes, "a_mao_ms": a_mao_ms}) if antes and a_mao else None


def _listar_comecos(
    trechos: list[tuple[float, float]], duracao_seg: float | None
) -> list[tuple[float, float, float]]:
    """(começo no bruto, início e fim na live) de cada trecho.

    Cada emenda fecha no quadro seguinte (D-1312), e o arquivo fica mais longo que a soma dos
    trechos: com 40 emendas, mais de 1 s. A diferença se reparte por igual entre eles.
    """
    pedida = sum(fim - inicio for inicio, fim in trechos)
    a_mais = max(0.0, (duracao_seg or pedida) - pedida) / max(1, len(trechos))
    comecos = []
    comeco = 0.0
    for inicio, fim in trechos:
        comecos.append((comeco, inicio, fim))
        comeco += fim - inicio + a_mais
    return comecos


def _listar_no_bruto(
    corrigidos: list[list[float]], trechos: list[tuple[float, float]], duracao_seg: float | None
) -> list[tuple[float, float]]:
    """Os pedaços corrigidos, da live para o tempo do bruto."""
    return [
        (comeco + (max(de, inicio) - inicio), comeco + (min(ate, fim) - inicio))
        for comeco, inicio, fim in _listar_comecos(trechos, duracao_seg)
        for de, ate in corrigidos
        if max(de, inicio) < min(ate, fim)
    ]


async def _conferir_e_soltar(corte_id: str, bruto: str) -> None:
    try:
        await _conferir(corte_id)
    finally:
        _em_voo.discard((corte_id, bruto))


async def _conferir(corte_id: str) -> None:
    async with AsyncSessionLocal() as db:
        corte = await db.get(Corte, corte_id)
        projeto = await db.get(Projeto, corte.projeto_id) if corte else None
    if corte is None or projeto is None:
        return
    anotado = _ler(corte.conferencia_do_bruto)
    if anotado is None:
        return
    trecho_seg = None
    interrompida = False
    try:
        conferencia, trecho_seg, *_ = await _medir_o_bruto(corte, projeto)
    except Exception as exc:  # noqa: BLE001 — o bruto está pronto; só não se sabe se ficou bom
        operational_error("SINCRONIA", f"corte {corte_id[:8]}: bruto sem conferência: {exc}")
        conferencia = Conferencia(Situacao.NAO_DEU)
        interrompida = True
    async with AsyncSessionLocal() as db, db.begin():
        agora = await db.get(Corte, corte_id)
        gravado = _ler(agora.conferencia_do_bruto) if agora else None
        # Refeito enquanto se media: esta conferência é do bruto anterior.
        if agora is None or gravado is None or gravado["bruto"] != anotado["bruto"]:
            return
        gravado |= {
            "situacao": conferencia.situacao,
            "sobra_ms": conferencia.sobra_ms,
            "interrompida": interrompida,
        }
        if trecho_seg is not None:
            gravado["trecho_seg"] = trecho_seg
        agora.conferencia_do_bruto = json.dumps(gravado)
    operational_info(
        "SINCRONIA",
        f"corte {corte_id[:8]}: corrigido {anotado['aplicado_ms']:+d} ms, "
        f"{conferencia.situacao} (sobra {conferencia.sobra_ms:+d} ms)",
    )


async def _medir_o_bruto(corte: Corte, projeto: Projeto) -> MedicaoDosPedacos:
    bruto = bruto_em_disco(corte.arquivo_clip_path, corte.projeto_id)
    if bruto is None:
        raise FileNotFoundError("o bruto saiu do disco")
    aplicada = trechos_do_bruto.ler_sincronia(bruto)
    trechos = trechos_do_bruto.ler_trechos(bruto)
    if not aplicada or not trechos:
        raise ValueError("bruto sem registro")
    corrigidos = _listar_no_bruto(aplicada.webcam, trechos, corte.duracao_clip_seg)
    return await medir_pedacos(bruto, corte, projeto, corrigidos)


async def medir_pedacos(
    bruto: Path, corte: Corte, projeto: Projeto, pedacos: list[tuple[float, float]]
) -> MedicaoDosPedacos:
    """Boca e voz nestes pedaços do bruto, com a webcam no lugar que o layout do corte diz.

    Espera a vez: só um bruto é medido de cada vez.
    """
    instantes = listar_janelas_do_bruto(pedacos)
    recorte = obter_recortes_das_camadas(corte, projeto)["webcam"]
    async with _vez_de_medir.obter():
        resolucao = await probe_resolucao(bruto)
        if not resolucao:
            raise ValueError("bruto ilegível")
        webcam = converter_caixa_em_pixels(recorte, *resolucao)
        janelas = (await _medir_camadas(bruto, instantes, {"webcam": webcam}))["webcam"]
    medida = json.loads(projeto.sincronia_da_live or "null")
    normal_ms = medida["camadas"]["webcam"].get("atraso_normal_ms") if medida else None
    return MedicaoDosPedacos(
        avaliar(janelas, normal_ms), achar_trecho_com_fala(janelas), len(janelas), len(instantes)
    )


async def obter_conferencia(corte_id: str) -> dict[str, Any] | None:
    """O que a Pós diz da correção deste bruto; `None` quando não há nada a dizer."""
    async with AsyncSessionLocal() as db:
        return descrever(await _obter_corte(db, corte_id))


async def marcar_como_visto(corte_id: str) -> dict[str, Any] | None:
    """O operador tocou o trecho: já julgou de ouvido, e o aviso não precisa insistir."""
    async with AsyncSessionLocal() as db, db.begin():
        corte = await _obter_corte(db, corte_id)
        if anotado := _ler(corte.conferencia_do_bruto):
            corte.conferencia_do_bruto = json.dumps({**anotado, "visto": True})
        return descrever(corte)


async def conferir_de_novo(corte_id: str) -> None:
    """A conferência que falhou ou parou no meio, refeita a pedido do operador."""
    em_voo = None
    try:
        async with AsyncSessionLocal() as db, db.begin():
            corte = await _obter_corte(db, corte_id)
            anotado = descrever(corte)
            if anotado is None or not anotado["interrompida"]:
                return
            pedida = (corte_id, anotado["bruto"])
            # O segundo clique chega antes de o primeiro gravar: ela já está em curso.
            if pedida in _em_voo:
                return
            em_voo = pedida
            _em_voo.add(em_voo)
            gravado = _ler(corte.conferencia_do_bruto) or {}
            de_novo = {"situacao": Situacao.CONFERINDO, "interrompida": False, "visto": False}
            corte.conferencia_do_bruto = json.dumps(gravado | de_novo)
    except BaseException:
        # Sem gravar não há conferência: a marca presa faria o próximo pedido não fazer nada.
        _em_voo.discard(em_voo)
        raise
    fire_and_forget(_conferir_e_soltar(*em_voo), name=f"sincronia-bruto-{corte_id[:8]}")


async def _obter_corte(db: AsyncSession, corte_id: str) -> Corte:
    corte = await db.get(Corte, corte_id)
    if corte is None:
        raise NaoEncontrado("Corte não encontrado")
    return corte


def descrever(corte: Corte) -> dict[str, Any] | None:
    """A conferência do bruto que está no corte; `None` se a gravada é de outro."""
    anotado = _ler(corte.conferencia_do_bruto)
    # A anotação é de um bruto anterior: o de agora o operador acertou à mão.
    if not anotado or Path(corte.arquivo_clip_path or "").name != anotado["bruto"]:
        return None
    if anotado["situacao"] == Situacao.CONFERINDO and (corte.id, anotado["bruto"]) not in _em_voo:
        anotado |= {"situacao": Situacao.NAO_DEU, "interrompida": True}
    bruto = bruto_em_disco(corte.arquivo_clip_path, corte.projeto_id)
    trechos = (trechos_do_bruto.ler_trechos(bruto) if bruto else None) or []
    anotado["trecho_na_live_seg"] = _achar_na_live(
        anotado["trecho_seg"], trechos, corte.duracao_clip_seg
    )
    return anotado


def _achar_na_live(
    no_bruto_seg: float, trechos: list[tuple[float, float]], duracao_seg: float | None
) -> float | None:
    """O instante da live que o bruto mostra ali: é nela que o editor da fase 1 trabalha."""
    achado = None
    for comeco, inicio, fim in _listar_comecos(trechos, duracao_seg):
        if no_bruto_seg >= comeco:
            achado = round(min(inicio + no_bruto_seg - comeco, fim), 3)
    return achado


def _ler(coluna: str | None) -> dict[str, Any] | None:
    try:
        return json.loads(coluna or "null")
    except (TypeError, ValueError):
        return None
