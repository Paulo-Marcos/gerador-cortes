"""Os capítulos que a IA devolve, conferidos na fala do corte antes de entrar na descrição (RN-74)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from app.core.logging import operational_error
from app.database import AsyncSessionLocal
from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.compartilhado.tempo_da_live import Trecho
from app.domain.corte.capitulos import capitulos_no_video, tempo_do_capitulo
from app.domain.corte.capitulos_por_ponto import (
    CapitulosRecusados,
    Marca,
    ler_capitulos,
    prender_as_marcas,
)
from app.domain.corte.pontos_da_fala import (
    Ponto,
    pedido_dos_capitulos,
    pontos_da_fala,
    versao_da_fala,
)
from app.models import Corte, MetadadoCorte, Projeto
from app.services.canal.editorial_skills import SkillResolvida
from app.services.capitulos_do_corte import (
    PRESOS_NA_FALA,
    RECUSA,
    TRECHOS_LIDOS,
    sem_tempo_confiavel,
)
from app.services.capitulos_do_roteiro import com_os_capitulos_do_roteiro, vem_do_roteiro
from app.services.claude_ia import SKILL_METADADOS, gerar_json
from app.services.regioes_do_bruto import trechos_de_hoje
from sqlalchemy import select

# O resultado da IA leva junto os pontos que ela leu: a fala pode mudar enquanto ela pensa.
PONTOS_LIDOS = "pontos_lidos"
_VERSAO = "versao_da_fala"
_SO_OS_CAPITULOS = (
    "Este pedido é só dos capítulos do vídeo abaixo. Títulos, sinopse, hashtags e tags já "
    "existem.\n\n=== FALA DO VÍDEO ===\n"
)


def pontos_do_corte(corte: Corte) -> list[Ponto]:
    """A fala do corte de agora em pontos; vazio quando ela não tem tempo."""
    try:
        return pontos_da_fala(json.loads(corte.transcricao_final or "[]"))
    except (TypeError, ValueError):
        return []


def linhas_da_fala(pontos: Sequence[Ponto]) -> str:
    return "\n".join(ponto.linha for ponto in pontos)


def pedido_manual(corte: Corte) -> tuple[str, str, dict[str, Any]]:
    """Para o prompt de copiar: a fala, o pedido do fim e o que a resposta traz a mais.

    A versão da fala volta com a resposta: o número de um ponto não vale se o corte mudar.
    """
    pontos = pontos_do_corte(corte)
    if not pontos:
        return "", "", {}
    versao = versao_da_fala(pontos)
    volta = f'\n- Repita na resposta, ao lado de `chapters`: "{_VERSAO}": "{versao}"'
    formato = {"chapters": [{"ponto": 1, "titulo": ""}], _VERSAO: versao}
    return linhas_da_fala(pontos), pedido_dos_capitulos(pontos) + volta, formato


async def com_capitulos_aceitos(
    resultado: dict[str, Any],
    pontos: Sequence[Ponto],
    trechos: Sequence[Trecho],
    provider: ProviderIA,
    skill: SkillResolvida,
    corte_id: str,
    substituir: bool,
) -> dict[str, Any]:
    """O resultado da IA; se os capítulos não servem, pede só eles de novo, uma vez.

    A segunda resposta passa pela mesma conferência ao gravar. Se ela não vem, o resto da
    primeira, que já foi paga, entra do mesmo jeito.
    """
    if not pontos:
        return resultado
    try:
        ler_capitulos(resultado.get("chapters"), pontos, _duracao(trechos))
    except CapitulosRecusados as recusa:
        # Os da IA nem entram: valem as perguntas do roteiro, ou a descrição do operador.
        if await vem_do_roteiro(corte_id) or (not substituir and await _ja_tem_descricao(corte_id)):
            return resultado
        try:
            chapters = await pedir_capitulos(pontos, provider, skill, corte_id, str(recusa))
        except Exception as erro:  # noqa: BLE001 — a primeira resposta não se perde
            operational_error("Metadados", f"Capítulos de {corte_id} sem segunda chance: {erro}")
            return resultado
        return {**resultado, "chapters": chapters}
    return resultado


async def _ja_tem_descricao(corte_id: str) -> bool:
    """A do operador fica (D-1043): capítulo para ela não se paga."""
    async with AsyncSessionLocal() as db:
        consulta = select(MetadadoCorte.descricao_youtube)
        texto = await db.scalar(consulta.where(MetadadoCorte.corte_id == corte_id))
    return bool((texto or "").strip())


def a_consertar(meta: MetadadoCorte, corte: Corte) -> bool:
    """Se há uma lista sem tempo confiável, e fala em que achar o lugar dela."""
    return sem_tempo_confiavel(meta, corte) and bool(pontos_do_corte(corte))


async def pedir_capitulos(
    pontos: Sequence[Ponto],
    provider: ProviderIA,
    skill: SkillResolvida,
    corte_id: str,
    recusa: str = "",
) -> Any:
    prompt = _SO_OS_CAPITULOS + linhas_da_fala(pontos) + pedido_dos_capitulos(pontos)
    if recusa:
        prompt += f"\n\nA resposta anterior não serviu: {recusa}."
    prompt += '\n\nResponda só com este JSON: {"chapters": [{"ponto": 1, "titulo": ""}]}'
    resposta = await gerar_json(provider, prompt, skill, SKILL_METADADOS, corte_id=corte_id)
    chapters = resposta.get("chapters") if isinstance(resposta, dict) else None
    if chapters is None:
        raise CapitulosRecusados("a resposta não trouxe uma lista de capítulos")
    return chapters


async def com_os_capitulos_conferidos(
    corte: Corte, projeto: Projeto, resultado: dict[str, Any]
) -> dict[str, Any]:
    """O resultado com os `chapters` no segundo da fala, ou sem nenhum e com o motivo.

    No vídeo montado valem as perguntas do roteiro, quando o YouTube as mostraria (RN-77).
    """
    return await com_os_capitulos_do_roteiro(corte, projeto, _conferidos(corte, resultado))


def _conferidos(corte: Corte, resultado: dict[str, Any]) -> dict[str, Any]:
    trechos = resultado.get(TRECHOS_LIDOS) or trechos_de_hoje(corte)
    try:
        marcas = _marcas(corte, resultado, _duracao(trechos))
    except CapitulosRecusados as recusa:
        return {**resultado, "chapters": [], RECUSA: str(recusa)}
    presos = prender_as_marcas(marcas, trechos)
    chapters = [
        {"inicio": tempo_do_capitulo(c.inicio_seg), "titulo": c.titulo}
        for c in capitulos_no_video(presos, trechos)
    ]
    return {
        **resultado,
        "chapters": chapters,
        TRECHOS_LIDOS: list(trechos),
        PRESOS_NA_FALA: presos,
    }


def _marcas(corte: Corte, resultado: dict[str, Any], fim: float) -> list[Marca]:
    chapters, lidos = resultado.get("chapters"), resultado.get(PONTOS_LIDOS)
    if lidos is not None:
        return ler_capitulos(chapters, lidos, fim)
    pontos = pontos_do_corte(corte)
    por_ponto = any(isinstance(c, dict) and c.get("ponto") is not None for c in chapters or [])
    if por_ponto and resultado.get(_VERSAO) != versao_da_fala(pontos):
        raise CapitulosRecusados("a fala do corte mudou depois que o prompt foi copiado")
    return ler_capitulos(chapters, pontos, fim, colado=True)


def _duracao(trechos: Sequence[Trecho]) -> float:
    return sum(fim - inicio for inicio, fim in trechos)
