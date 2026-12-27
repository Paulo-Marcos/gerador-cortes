"""CRUD de presets de layout YouTube (F-048 / F-060).

Tipos suportados:
  - completo: payload e um YoutubeLayout (modo/fundo/placa/compartilhada/full).
  - posicionamento: payload e `{compartilhada, fundo, placa}` (F-060). Payloads
    legados (bloco compartilhada direto) sao aceitos na escrita e re-embrulhados.
  - posicionamento_full: payload e `{full: {crop, slot}, fundo, placa}` (F-060).
  - palco_short: payload e `{arranjo, janela_cheia, recortes, ajustes, fundo,
    legenda_cor, legenda_fonte, legenda_x, legenda_y, legenda_largura}` — o
    palco VERTICAL, com catalogo proprio. Separado dos de cima porque os nomes
    deles sao cenas do OBS ("Comp. 2 OBS") e o vocabulario do short e outro.
  - gancho_short (D-594): payload e `{cor, realce, fonte, tamanho, duracao}` — a
    aparencia do titulo-gancho da abertura, escolhida uma vez por corte.

Os payloads sao normalizados via app.domain.corte.youtube_layout antes de persistir,
garantindo que o que sai pelo GET ja vem no shape consumido pelo painel.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Literal

from app.database import get_db
from app.domain.canal.palco_componentes import (
    FUNDOS,
    PADRAO,
    TIPOS_DE_PRESET_COM_ESTILO,
    estilo_do_preset,
    mesclar,
)
from app.domain.corte import estilo_da_capa
from app.domain.corte.youtube_layout import (
    DEFAULT_CROP_FACECAM,
    DEFAULT_CROP_TELA,
    DEFAULT_FULL_CROP,
    DEFAULT_FULL_SLOT,
    DEFAULT_SLOT_FACECAM,
    DEFAULT_SLOT_TELA,
    _normalizar_full_config,
    _normalizar_fundo,
    _normalizar_placa,
    _normalizar_quantidade_telas,
    _normalizar_retangulo,
    normalizar_layout_youtube,
)
from app.domain.corte.zona_card import normalizar_zona_card
from app.domain.short import gancho_short, legenda_short
from app.models import Corte, LayoutPreset, Short
from app.routers.palco_padrao_schemas import (
    PalcoPadraoAcimaRequest,
    PalcoPadraoAcimaResponse,
    QuemSegueOPalcoResponse,
)
from app.routers.resposta_api import RespostaApi
from app.services import gancho_padrao_do_canal, palco_padrao
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter()

TIPOS_DE_PRESET = (
    "completo",
    "posicionamento",
    "posicionamento_full",
    "palco_short",
    "gancho_short",
    "capa_tiktok",
)
TIPOS_VALIDOS = set(TIPOS_DE_PRESET)


class LayoutPresetResponse(RespostaApi):
    """O `payload` muda de forma com o `tipo` (ver o topo do módulo) e já sai
    normalizado; quem o lê por tipo é a tela (D-722)."""

    id: str
    nome: str
    tipo: Literal[TIPOS_DE_PRESET]
    payload: dict[str, Any]
    criado_em: datetime
    atualizado_em: datetime


class CriarPresetRequest(BaseModel):
    nome: str = Field(..., min_length=1, max_length=120)
    tipo: str = Field(
        ...,
        pattern="^(completo|posicionamento|posicionamento_full|palco_short|gancho_short|capa_tiktok)$",
    )
    payload: dict[str, Any]


class AtualizarPresetRequest(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=120)
    payload: dict[str, Any] | None = None


def _normalizar_payload(tipo: str, payload: Any) -> dict[str, Any]:
    """O payload normalizado do tipo, com o estilo do palco quando ele o declara (D-921)."""
    normalizado = _normalizar_payload_do_tipo(tipo, payload)
    if tipo not in TIPOS_DE_PRESET_COM_ESTILO:
        return normalizado
    estilo = estilo_do_preset(payload)
    if estilo:
        normalizado["estilo"] = estilo
    # D-923: o palco do tipo (cabeçalho, placa, cards, janelas do short) viaja
    # com o preset, validado e inteiro: aplicar o preset reproduz o palco salvo.
    if isinstance(payload.get("palco"), dict):
        palco = mesclar(PADRAO, payload["palco"]).para_dict()
        palco["cabecalho"].pop("imagem", None)  # a imagem é do canal, não do preset
        normalizado["palco"] = palco
    return normalizado


def _normalizar_payload_do_tipo(tipo: str, payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="payload deve ser objeto JSON")

    if tipo == "completo":
        return normalizar_layout_youtube(payload)

    if tipo == "capa_tiktok":
        # D-933: o mesmo contrato do estilo da capa do canal, parcial (RN-10):
        # aplicar o preset é gravar este payload como o estilo do canal.
        return estilo_da_capa.normalizar(payload, FUNDOS)

    if tipo == "palco_short":
        # D-509: o palco do SHORT — como a tela monta, o que cada janela mostra
        # e a cor por tras. Nao reaproveita `posicionamento` porque la o payload
        # fala de facecam/tela em 1920x1080, e aqui fala de arranjo e regioes
        # num quadro vertical.
        #
        # Sem defaults inventados: chave ausente e HERANCA, e materializar aqui
        # congelaria o palco do dia em que o preset foi salvo (mesma regra do
        # layout do horizontal).
        recortes = payload.get("recortes")
        return {
            "arranjo": str(payload.get("arranjo") or ""),
            "janela_cheia": str(payload.get("janela_cheia") or ""),
            "recortes": _normalizar_recortes(recortes),
            # D-561: o TAMANHO das janelas no quadro do short.
            #
            # A D-559 deu ao operador um jeito de encolher o palco para o fundo
            # do canal aparecer — e o preset nao guardava isso. Ele montava o
            # palco, salvava, aplicava noutro trecho e o tamanho voltava ao do
            # arranjo, sem nada na tela explicando o pulo. Um preset que descreve
            # meio palco e pior que nenhum: parece que funcionou.
            #
            # Sao os mesmos retangulos nomeados dos recortes, so que no quadro do
            # short (1080x1920) em vez do quadro-fonte. Quem trava a faixa e o
            # `aplicar_ajustes` do dominio, na leitura, como sempre foi.
            "ajustes": _normalizar_recortes(payload.get("ajustes")),
            "fundo": str(payload.get("fundo") or ""),
            # D-563: a cor do realce da legenda. Faz parte do palco porque foi
            # escolhida olhando para ele — a legenda e a camada que vai por cima.
            "legenda_cor": str(payload.get("legenda_cor") or ""),
            "legenda_fonte": str(payload.get("legenda_fonte") or ""),
            # D-605: e ONDE a legenda senta. Entra aqui pelo mesmo argumento da
            # cor: o lugar foi escolhido olhando para ESTE arranjo, e um preset
            # que descreve o palco mas nao diz onde a legenda cabe nele devolve o
            # problema que originou a demanda — a legenda em cima da pessoa.
            #
            # Parcial de proposito (`lugar_do_preset`): zero significa "este
            # preset nao decide", e todo palco salvo antes desta demanda volta
            # com zero e continua desenhando a legenda onde sempre desenhou.
            **legenda_short.lugar_do_preset(payload),
        }

    if tipo == "gancho_short":
        # D-594: a aparencia do gancho ganhou preset proprio, e SAIU do palco.
        # Na D-585 ela viajava dentro do preset de palco, mas o normalizador
        # acima nunca a guardou — todo palco salvo desde entao chegava sem cor.
        # Dar ao gancho um preset seu separa donos: o palco cuida da tela, este
        # cuida do letreiro.
        return gancho_short.normalizar_preset(payload)

    if tipo == "posicionamento_full":
        # F-060: {full: {crop, slot}, fundo, placa}. Aceita tambem {crop, slot}
        # direto no topo, por simetria com o legado do posicionamento.
        bruto = payload.get("full") if isinstance(payload.get("full"), dict) else payload
        return {
            "full": _normalizar_full_config(
                bruto, {"crop": DEFAULT_FULL_CROP, "slot": DEFAULT_FULL_SLOT}
            ),
            "fundo": _normalizar_fundo(payload.get("fundo")),
            "placa": _normalizar_placa(payload.get("placa")),
        }

    # posicionamento: shape novo {compartilhada, fundo, placa} (F-060). Payload
    # legado (bloco compartilhada direto no topo) e re-embrulhado.
    # O isinstance no proprio `bruto` (e nao numa segunda chamada a `.get`) e o
    # que deixa o pyright saber que ele e um dict: antes cada `bruto.get` contava
    # como acesso a valor talvez-None (catraca D-773).
    bruto = payload.get("compartilhada")
    if not isinstance(bruto, dict):
        bruto = payload
    compartilhada = {
        "telas": _normalizar_quantidade_telas(bruto.get("telas")),
        "crop_facecam": _normalizar_retangulo(bruto.get("crop_facecam"), DEFAULT_CROP_FACECAM),
        "crop_tela": _normalizar_retangulo(bruto.get("crop_tela"), DEFAULT_CROP_TELA),
        "slot_facecam": _normalizar_retangulo(bruto.get("slot_facecam"), DEFAULT_SLOT_FACECAM),
        "slot_tela": _normalizar_retangulo(bruto.get("slot_tela"), DEFAULT_SLOT_TELA),
    }
    # D-904: a zona dos cards so vai ao preset quando foi definida (RN-10).
    zona_card = normalizar_zona_card(bruto.get("zona_card"))
    if zona_card is not None:
        compartilhada["zona_card"] = zona_card
    return {
        "compartilhada": compartilhada,
        "fundo": _normalizar_fundo(payload.get("fundo")),
        "placa": _normalizar_placa(payload.get("placa")),
    }


def _normalizar_recortes(valor: Any) -> dict[str, dict[str, int]]:
    """Os recortes de um preset de palco de short, em pixels do quadro-fonte.

    Retangulo invalido e DESCARTADO, nao substituido por um default: um preset
    que "conserta" um recorte quebrado aplicaria uma janela que ninguem marcou,
    e o operador veria o enquadramento errado sem saber de onde veio.
    """
    if not isinstance(valor, dict):
        return {}
    limpos: dict[str, dict[str, int]] = {}
    for nome, retangulo in valor.items():
        if not isinstance(retangulo, dict):
            continue
        try:
            lados = {lado: int(float(retangulo[lado])) for lado in ("x", "y", "w", "h")}
        except (KeyError, TypeError, ValueError):
            continue
        if lados["w"] > 0 and lados["h"] > 0:
            limpos[str(nome)] = lados
    return limpos


def _serializar(preset: LayoutPreset) -> dict[str, Any]:
    try:
        payload = json.loads(preset.payload or "{}")
    except json.JSONDecodeError:
        payload = {}
    return {
        "id": preset.id,
        "nome": preset.nome,
        "tipo": preset.tipo,
        "payload": payload,
        "criado_em": preset.criado_em,
        "atualizado_em": preset.atualizado_em,
    }


@router.get("/layout", response_model=list[LayoutPresetResponse])
async def listar_presets(
    tipo: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    if tipo is not None and tipo not in TIPOS_VALIDOS:
        raise HTTPException(status_code=400, detail=f"tipo invalido: {tipo}")

    stmt = select(LayoutPreset).order_by(LayoutPreset.criado_em.desc())
    if tipo is not None:
        stmt = stmt.where(LayoutPreset.tipo == tipo)
    result = await db.execute(stmt)
    presets = result.scalars().all()
    return [_serializar(p) for p in presets]


@router.post("/layout", response_model=LayoutPresetResponse)
async def criar_preset(
    body: CriarPresetRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    payload_normalizado = _normalizar_payload(body.tipo, body.payload)
    preset = LayoutPreset(
        id=str(uuid.uuid4()),
        nome=body.nome.strip(),
        tipo=body.tipo,
        payload=json.dumps(payload_normalizado, ensure_ascii=False),
    )
    db.add(preset)
    await db.flush()
    return _serializar(preset)


@router.put("/layout/{preset_id}", response_model=LayoutPresetResponse)
async def atualizar_preset(
    preset_id: str,
    body: AtualizarPresetRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    preset = await db.get(LayoutPreset, preset_id)
    if preset is None:
        raise HTTPException(status_code=404, detail="Preset nao encontrado")

    if body.nome is not None:
        preset.nome = body.nome.strip()
    if body.payload is not None:
        payload_normalizado = _normalizar_payload(preset.tipo, body.payload)
        preset.payload = json.dumps(payload_normalizado, ensure_ascii=False)

    await db.flush()
    return _serializar(preset)


async def _soltar_quem_apontava(db: AsyncSession, preset_id: str) -> None:
    """RN-10: vazio e "nao escolhi", e herda; o id de um preset apagado nao e nada.

    O corte que apontava para o gancho apagado nao recebia nem o do canal, e a
    tela dizia "padrao do canal". O trecho marcado com o palco apagado aparecia
    como quem segue o padrao do corte, tendo palco proprio.
    """
    for modelo, coluna in (
        (Corte, Corte.gancho_padrao),
        (Corte, Corte.palco_short_preset),
        (Short, Short.palco_preset),
        (Short, Short.palco_short_preset),
    ):
        await db.execute(update(modelo).where(coluna == preset_id).values({coluna: ""}))


@router.delete("/layout/{preset_id}", status_code=204, response_class=Response)
async def deletar_preset(
    preset_id: str,
    db: AsyncSession = Depends(get_db),
    so_se_livre: bool = False,
) -> Response:
    """`so_se_livre` (RN-81): recusa apagar o palco que um corte, uma live ou o canal segue."""
    preset = await db.get(LayoutPreset, preset_id)
    if preset is None:
        raise HTTPException(status_code=404, detail="Preset nao encontrado")
    if so_se_livre:
        await palco_padrao.exigir_sem_seguidores(db, preset_id)
    await palco_padrao.soltar_preset(db, preset_id)  # RN-81
    await db.delete(preset)
    await _soltar_quem_apontava(db, preset_id)
    # D-901: o padrão do canal não pode apontar para um preset que não existe.
    if preset_id == gancho_padrao_do_canal.ler():
        await gancho_padrao_do_canal.escolher("")
    return Response(status_code=204)


class GanchoPadraoDoCanalResponse(RespostaApi):
    # "" = o canal não tem padrão: cada corte escolhe o seu.
    preset_id: str


class GanchoPadraoDoCanalRequest(BaseModel):
    preset_id: str = ""


@router.get("/gancho/padrao-do-canal", response_model=GanchoPadraoDoCanalResponse)
async def ler_gancho_padrao_do_canal():
    """D-901: o preset de gancho com que todo corte do canal nasce."""
    return {"preset_id": gancho_padrao_do_canal.ler()}


@router.put("/gancho/padrao-do-canal", response_model=GanchoPadraoDoCanalResponse)
async def escolher_gancho_padrao_do_canal(body: GanchoPadraoDoCanalRequest):
    """D-901: aponta o padrão do canal; "" tira. O corte que escolheu o seu não muda."""
    return await gancho_padrao_do_canal.escolher(body.preset_id)


@router.put("/palco/padrao-do-canal", response_model=PalcoPadraoAcimaResponse)
async def escolher_palco_padrao_do_canal(body: PalcoPadraoAcimaRequest):
    """RN-81: o palco dos shorts de todo corte que não herda um mais próximo; "" tira."""
    return await palco_padrao.escolher_do_canal(body.preset_id)


@router.put("/palco/padrao-da-live/{projeto_id}", response_model=PalcoPadraoAcimaResponse)
async def escolher_palco_padrao_da_live(projeto_id: str, body: PalcoPadraoAcimaRequest):
    """RN-81: o palco dos shorts dos cortes desta live que não escolheram o próprio; "" tira."""
    return await palco_padrao.escolher_da_live(projeto_id, body.preset_id)


@router.get("/palco/{preset_id}/quem-segue", response_model=QuemSegueOPalcoResponse)
async def ler_quem_segue_o_palco(preset_id: str):
    """RN-81: quantos cortes e lives, e se o canal, passam a herdar se o preset for apagado."""
    return await palco_padrao.quem_segue(preset_id)
