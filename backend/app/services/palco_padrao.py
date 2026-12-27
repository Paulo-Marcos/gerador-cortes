"""O palco padrão dos shorts, com herança: corte > live > canal (RN-81).

O corte já apontava um preset de palco (D-570). Aqui entram os dois degraus de
cima: a live (`Projeto.palco_padrao`) e o canal (no `settings.db`, ao lado do
gancho padrão). A herança é viva: tudo se resolve na LEITURA, e nenhum id nem
valor desce de um nível para o outro (RN-10).

O preset leva também os componentes do palco (nome, @, cabeçalho). Ao ESCOLHER um
preset no corte, a tela os grava no corte (D-960). O preset HERDADO não grava nada:
os componentes dele saem daqui (`componentes_herdados`) para a prévia e o render.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass

from app.core import channel_paths
from app.database import AsyncSessionLocal
from app.domain.canal.palco_do_escopo import PalcoHerdado
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.domain.short import cascata_do_palco
from app.infrastructure import gancho_padrao_store
from app.models import Corte, LayoutPreset, Projeto, Short
from app.services import ajustes_do_palco, escolha_do_palco
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

TIPO_PALCO = "palco_short"


def _json_dict(bruto: str | None) -> dict:
    try:
        dados = json.loads(bruto or "{}")
    except json.JSONDecodeError:
        return {}
    return dados if isinstance(dados, dict) else {}


def tem_palco_proprio(short: Short) -> bool:
    """O trecho decidiu alguma parte do palco por conta propria.

    Aplicar um preset no trecho COPIA os valores (D-552), entao um trecho com
    o mesmo preset do padrao tambem conta: ele parece seguir, mas congelou o
    preset do dia em que foi aplicado.
    """
    return bool(
        short.arranjo_palco
        or short.janela_cheia
        or short.fundo_editorial
        or short.legenda_cor
        or short.legenda_fonte
        # D-605: o lugar conta como palco proprio. Sem isto, um trecho com a
        # legenda subida para fugir da cara de alguem apareceria como "segue o
        # padrao", e o aviso de customizados mentiria sobre quantos fogem dele.
        or (short.legenda_x or 0) > 0
        or (short.legenda_y or 0) > 0
        or (short.legenda_largura or 0) > 0
        or short.palco_preset
        or _json_dict(short.ajustes_palco)
        or _json_dict(short.recortes_palco)
    )


def componentes_do(payload: dict | None) -> dict:
    """O palco que viaja no preset (D-923), ou {}."""
    palco = (payload or {}).get("palco")
    return palco if isinstance(palco, dict) else {}


@dataclass(frozen=True)
class PalcoResolvido:
    """O preset que vale num nível, e de onde ele veio (`""` = ninguém escolheu)."""

    preset: LayoutPreset | None = None
    origem: str = cascata_do_palco.SEM_ORIGEM

    @property
    def id(self) -> str:
        return self.preset.id if self.preset else ""

    @property
    def payload(self) -> dict | None:
        """O que o preset guarda; None quando não há preset."""
        if self.preset is None:
            return None
        return _json_dict(self.preset.payload)

    @property
    def componentes(self) -> dict:
        """O nome, o @ e o resto do palco que o preset leva; {} no preset antigo, sem eles."""
        return componentes_do(self.payload)

    def resumo(self) -> dict:
        return {
            "id": self.id,
            "nome": self.preset.nome if self.preset else "",
            "origem": self.origem,
        }


@dataclass(frozen=True)
class CascataDoCorte:
    """O que cada nível escolheu para um corte, com os presets à mão."""

    do_corte: str
    da_live: str
    do_canal: str
    presets: Sequence[LayoutPreset]

    def _resolver(self, do_corte: str) -> PalcoResolvido:
        por_id = {p.id: p for p in self.presets if p.tipo == TIPO_PALCO}
        preset_id, origem = cascata_do_palco.palco_que_vale(
            do_corte, self.da_live, self.do_canal, por_id
        )
        return PalcoResolvido(por_id.get(preset_id), origem)

    @property
    def vale(self) -> PalcoResolvido:
        return self._resolver(self.do_corte)

    @property
    def herda(self) -> PalcoResolvido:
        """O que valeria se o corte não tivesse escolhido."""
        return self._resolver("")


def _banco_e_canal():
    return channel_paths.settings_db_path(), channel_paths.active_channel_root().name


def do_canal() -> str:
    """O id do palco padrão do canal ativo, ou "" quando o canal não tem."""
    return gancho_padrao_store.ler(*_banco_e_canal(), do="palco")


async def ler_cascata(
    db: AsyncSession, corte: Corte, presets: Sequence[LayoutPreset] | None = None
) -> CascataDoCorte:
    """O que o corte, a live dele e o canal escolheram."""
    if presets is None:
        consulta = select(LayoutPreset).where(LayoutPreset.tipo == TIPO_PALCO)
        presets = (await db.scalars(consulta)).all()
    da_live = await db.scalar(select(Projeto.palco_padrao).where(Projeto.id == corte.projeto_id))
    return CascataDoCorte(corte.palco_padrao or "", da_live or "", do_canal(), presets)


async def componentes_herdados(db: AsyncSession, corte: Corte | None) -> PalcoHerdado | None:
    """Os componentes do palco que o corte HERDA; None se ele escolheu o próprio.

    O corte que escolheu já os tem gravados: resolvê-los de novo mudaria vídeo de
    quem nunca pediu mudança.
    """
    if corte is None:
        return None
    vale = (await ler_cascata(db, corte)).vale
    if vale.origem == cascata_do_palco.ORIGEM_CORTE or not vale.componentes:
        return None
    escopo = "projeto" if vale.origem == cascata_do_palco.ORIGEM_LIVE else "canal"
    return PalcoHerdado(escopo, vale.componentes)


async def herdado_no_tipo(corte_id: str | None, tipo: str) -> PalcoHerdado | None:
    """O mesmo, pelo id do corte e só no short: o horizontal tem a cascata dele."""
    if tipo != "short" or not corte_id:
        return None
    async with AsyncSessionLocal() as db:
        return await componentes_herdados(db, await db.get(Corte, corte_id))


async def _preset_de_palco(db: AsyncSession, preset_id: str) -> LayoutPreset:
    preset = await db.get(LayoutPreset, preset_id)
    if preset is None or preset.tipo != TIPO_PALCO:
        raise NaoEncontrado(f"Preset de palco {preset_id!r} não encontrado")
    return preset


async def _exigir_preset(db: AsyncSession, preset_id: str) -> None:
    if preset_id:
        await _preset_de_palco(db, preset_id)


async def escolher_da_live(projeto_id: str, preset_id: str) -> dict:
    """Aponta o palco padrão da live; "" tira. Nada é copiado para os cortes."""
    async with AsyncSessionLocal() as db, db.begin():
        await _exigir_preset(db, preset_id)
        projeto = await db.get(Projeto, projeto_id)
        if projeto is None:
            raise NaoEncontrado(f"Live {projeto_id!r} não encontrada")
        projeto.palco_padrao = preset_id or None
    return {"preset_id": preset_id}


async def escolher_do_canal(preset_id: str) -> dict:
    """Aponta o palco padrão do canal; "" tira."""
    async with AsyncSessionLocal() as db:
        await _exigir_preset(db, preset_id)
    gancho_padrao_store.gravar(*_banco_e_canal(), preset_id, do="palco")
    return {"preset_id": preset_id}


def soltar_componentes(corte_id: str) -> None:
    """Tira do corte os componentes do short: ele volta a herdar.

    Escolher um preset já troca todos eles; voltar a herdar é a mesma troca. Sem
    isto o corte ficava com o arranjo da live e o cabeçalho do preset antigo.
    """
    escolha_do_palco.gravar("corte", corte_id, "short", {})


async def quem_segue(preset_id: str) -> dict:
    """Quem aponta para o preset: é quem passa a herdar se ele for apagado."""
    async with AsyncSessionLocal() as db:
        preset = await _preset_de_palco(db, preset_id)
        cortes = (await db.scalars(select(Corte).where(Corte.palco_padrao == preset_id))).all()
        lives = await db.scalar(
            select(func.count()).select_from(Projeto).where(Projeto.palco_padrao == preset_id)
        )
        componentes = componentes_do(_json_dict(preset.payload))
    return ajustes_do_palco.quem_segue(cortes, lives or 0, preset_id == do_canal(), componentes)


class PalcoEmUso(PedidoInvalido):
    """O preset ainda é o palco padrão de alguém; a tela pergunta e pede de novo."""

    codigo = "palco_em_uso"


async def exigir_sem_seguidores(db: AsyncSession, preset_id: str) -> None:
    """Quem conta e quem apaga é o servidor: a tela pode pedir antes de saber quem segue."""
    corte = await db.scalar(select(Corte.id).where(Corte.palco_padrao == preset_id).limit(1))
    live = await db.scalar(select(Projeto.id).where(Projeto.palco_padrao == preset_id).limit(1))
    if corte or live or preset_id == do_canal():
        raise PalcoEmUso("Este preset é o palco padrão de um corte, de uma live ou do canal.")


async def soltar_preset(db: AsyncSession, preset_id: str) -> None:
    """Antes de o preset sair: quem o seguia volta a herdar, sem restos dele."""
    cortes = await db.scalars(select(Corte).where(Corte.palco_padrao == preset_id))
    for corte in cortes.all():
        soltar_componentes(corte.id)
        corte.palco_padrao = ""
    lives = await db.scalars(select(Projeto).where(Projeto.palco_padrao == preset_id))
    for live in lives.all():
        live.palco_padrao = None
    if preset_id == do_canal():
        gancho_padrao_store.gravar(*_banco_e_canal(), "", do="palco")


async def juntar_os_palcos(db: AsyncSession, primeiro: Corte, segundo: Corte) -> None:
    """Na junção, o palco do primeiro manda, inclusive o que ele herda.

    O do segundo só entra quando o primeiro não tem palco nenhum.
    """
    if (await ler_cascata(db, primeiro)).vale.preset is None:
        primeiro.palco_padrao = primeiro.palco_padrao or segundo.palco_padrao


async def descrever(db: AsyncSession, corte: Corte) -> dict:
    """O palco que vale no corte, de onde vem, e o que cada nível escolheu."""
    cascata = await ler_cascata(db, corte)
    vale = cascata.vale
    proprio = vale.origem == cascata_do_palco.ORIGEM_CORTE
    return {
        # Id de um preset que não existe mais não é escolha: o corte já herda (RN-81).
        "palco_padrao": cascata.do_corte if proprio else "",
        "nome": vale.resumo()["nome"],
        "herda": cascata.herda.resumo(),
        "da_live": cascata.da_live,
        "do_canal": cascata.do_canal,
        "ajustes_do_corte": bool(escolha_do_palco.ler("corte", corte.id, "short")),
        "ajustes_a_mao": ajustes_do_palco.ajustes_a_mao(corte, vale.componentes) if proprio else [],
        "disponiveis": [{"id": p.id, "nome": p.nome} for p in cascata.presets],
    }
