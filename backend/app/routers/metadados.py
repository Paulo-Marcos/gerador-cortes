import json

from app.database import get_db
from app.domain.compartilhado.provider_ia import ProviderIA
from app.domain.corte.metadado_corte import (
    impedimento_da_capa,
    lista_de_textos,
    titulo_de_publicacao,
    titulo_para_a_capa,
)
from app.models import Corte, MetadadoCorte
from app.routers import metadados_schemas as esquemas
from app.routers.errors import erro_interno
from app.routers.resposta_api import MensagemDoCorteResponse, MensagemResponse
from app.services import refazer_capitulos
from app.services.capa_fora_do_video import capa_tiktok_fora_do_video
from app.services.capitulos_do_corte import (
    avisos_da_tela,
    conserto_que_nao_deu,
    descricao_da_tela,
)
from app.services.capitulos_por_ponto import a_consertar
from app.services.creditos_da_descricao import lives_sem_credito
from app.services.metadados import MetadadosService
from app.services.tasks import fire_and_forget
from app.services.thumbnail import ThumbnailService
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter()


class AtualizarMetadadoRequest(BaseModel):
    titulo_youtube: str | None = None
    descricao_youtube: str | None = None
    tags_youtube: list | None = None
    opcoes_titulo: list | None = None
    opcoes_texto_capa: list | None = None
    texto_capa: str | None = None
    prompt_thumbnail: str | None = None
    numero_serie: int | None = None
    cor_serie: str | None = None


@router.get(
    "/corte/{corte_id}",
    response_model=esquemas.MetadadoDoCorteResponse,
    response_model_exclude_unset=True,
)
async def obter_metadado(corte_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(MetadadoCorte).where(MetadadoCorte.corte_id == corte_id))
    meta = result.scalar_one_or_none()
    # D-713: as marcas editoriais moram no corte; a resposta continua trazendo-as
    # aqui, como antes, para a tela nao mudar.
    corte = await db.get(Corte, corte_id)
    marcas = {
        "is_fire": bool(corte.is_fire) if corte else False,
        "candidato_shorts": bool(corte.candidato_shorts) if corte else False,
    }
    faltam = (
        await lives_sem_credito(db, corte, meta.descricao_youtube if meta else "")
        if corte
        else None
    )
    # RN-71: só no vídeo montado; ausente no corte de uma live.
    credito = {} if faltam is None else {"lives_sem_credito": faltam}
    if not meta:
        return {
            "id": None,
            "corte_id": corte_id,
            "is_fire": marcas["is_fire"],
            "titulo_youtube": "",
            "descricao_youtube": "",
            "tags_youtube": [],
            "opcoes_titulo": [],
            "opcoes_texto_capa": [],
            "texto_capa": "",
            "prompt_thumbnail": "",
            "thumbnail_path": "",
            **credito,
        }
    return {
        **{c: getattr(meta, c) for c in meta.__table__.columns.keys()},
        **marcas,
        **credito,
        "tags_youtube": lista_de_textos(meta.tags_youtube),
        "opcoes_titulo": lista_de_textos(meta.opcoes_titulo),
        "opcoes_texto_capa": lista_de_textos(meta.opcoes_texto_capa),
        "avisos_dos_capitulos": avisos_da_tela(meta, corte),
        "conserto_que_nao_deu": conserto_que_nao_deu(meta),
        "capitulos_a_consertar": bool(corte and a_consertar(meta, corte)),
        "titulo_provisorio": bool(meta.titulo_youtube)
        and not titulo_de_publicacao(meta.titulo_youtube, ""),
        "impedimento_da_capa": impedimento_da_capa(titulo_para_a_capa(corte, meta), meta.texto_capa)
        if corte
        else "",
        "capa_tiktok_fora_do_video": capa_tiktok_fora_do_video(meta, corte),
    }


@router.post("/corte/{corte_id}/gerar", response_model=MensagemDoCorteResponse)
async def gerar_metadados(corte_id: str, db: AsyncSession = Depends(get_db)):
    """Dispara geração de metadados via Claude."""
    corte = await db.get(Corte, corte_id)
    if not corte:
        raise HTTPException(status_code=404, detail="Corte não encontrado")

    fire_and_forget(MetadadosService.gerar_metadados(corte_id), name=f"metadados-{corte_id[:8]}")
    return {"message": "Geração de metadados iniciada", "corte_id": corte_id}


@router.patch("/corte/{corte_id}", response_model=MensagemResponse)
async def atualizar_metadado(
    corte_id: str, body: AtualizarMetadadoRequest, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(MetadadoCorte).where(MetadadoCorte.corte_id == corte_id))
    meta = result.scalar_one_or_none()
    if not meta:
        raise HTTPException(status_code=404, detail="Metadados não encontrados")

    if body.titulo_youtube is not None:
        meta.titulo_youtube = body.titulo_youtube
    if body.descricao_youtube is not None:
        meta.descricao_youtube = await descricao_da_tela(db, meta, body.descricao_youtube)
    if body.tags_youtube is not None:
        meta.tags_youtube = json.dumps(body.tags_youtube)
    if body.opcoes_titulo is not None:
        meta.opcoes_titulo = json.dumps(body.opcoes_titulo)
    if body.opcoes_texto_capa is not None:
        meta.opcoes_texto_capa = json.dumps(body.opcoes_texto_capa)
    if body.texto_capa is not None:
        meta.texto_capa = body.texto_capa
    if body.prompt_thumbnail is not None:
        meta.prompt_thumbnail = body.prompt_thumbnail
    if body.numero_serie is not None:
        meta.numero_serie = body.numero_serie
    if body.cor_serie is not None:
        meta.cor_serie = body.cor_serie

    await db.commit()
    return {"message": "Metadados atualizados"}


@router.post("/corte/{corte_id}/capitulos/consertar", response_model=esquemas.ConsertoResponse)
async def consertar_capitulos(corte_id: str):
    """Acerta sozinho, uma vez, a lista antiga ou torta: os títulos ficam (RN-74)."""
    return {"consertou": await refazer_capitulos.consertar(corte_id)}


@router.post("/corte/{corte_id}/capitulos/refazer", response_model=MensagemResponse)
async def refazer_os_capitulos(corte_id: str, provider: ProviderIA | None = None):
    """Troca a lista de capítulos por uma nova, e só ela (RN-74)."""
    await refazer_capitulos.refazer(corte_id, provider)
    return {"message": "Capítulos refeitos"}


@router.post("/corte/{corte_id}/toggle-fire", response_model=esquemas.FireAlternadoResponse)
async def toggle_fire(corte_id: str, db: AsyncSession = Depends(get_db)):
    """Alterna o status 🔥 do título e do metadado. Cria o metadado se não existir."""
    try:
        resultado = await MetadadosService.toggle_fire(corte_id)
        return resultado
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise erro_interno(e) from e


@router.post("/corte/{corte_id}/gerar-thumbnail", response_model=MensagemDoCorteResponse)
async def gerar_thumbnail(corte_id: str, db: AsyncSession = Depends(get_db)):
    """Gera thumbnail via Gemini Imagen a partir do prompt."""
    await ThumbnailService.recusar_o_nome_provisorio(corte_id)
    fire_and_forget(ThumbnailService.gerar(corte_id), name=f"thumbnail-{corte_id[:8]}")
    return {"message": "Geração de thumbnail iniciada", "corte_id": corte_id}


@router.post("/corte/{corte_id}/gerar-prompt", response_model=MensagemDoCorteResponse)
async def gerar_prompt_route(corte_id: str, db: AsyncSession = Depends(get_db)):
    """Dispara geração do prompt da thumbnail via Claude usando texto e opções escolhidas."""
    corte = await db.get(Corte, corte_id)
    if not corte:
        raise HTTPException(status_code=404, detail="Corte não encontrado")

    fire_and_forget(
        MetadadosService.gerar_prompt_thumbnail(corte_id), name=f"prompt-thumb-{corte_id[:8]}"
    )
    return {"message": "Geração de prompt de thumbnail iniciada", "corte_id": corte_id}


@router.post("/corte/{corte_id}/thumbnail-manual", response_model=esquemas.ThumbnailEnviadaResponse)
async def upload_thumbnail_manual(
    corte_id: str, file: UploadFile = File(...), db: AsyncSession = Depends(get_db)
):
    """Upload manual de thumbnail gerada fora da plataforma."""
    try:
        content = await file.read()
        thumb_path = await ThumbnailService.upload_manual(corte_id, content, file.filename)
        return {"message": "Thumbnail enviada com sucesso", "thumbnail_path": thumb_path}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise erro_interno(e) from e


@router.get("/corte/{corte_id}/meta/prompt", response_model=esquemas.PromptManualResponse)
async def exportar_prompt_meta(corte_id: str, db: AsyncSession = Depends(get_db)):
    """Retorna o prompt de geração de metadados sem chamar a IA."""
    try:
        return await MetadadosService.montar_prompt_meta(corte_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise erro_interno(e) from e


class ImportarMetaRequest(BaseModel):
    opcoes_titulo: list = []
    opcoes_texto_capa: list = []
    sinopse: str = ""
    hashtags: list = []
    titulo: str | None = None
    # RN-74: por ponto da fala, com a versão que veio no prompt, ou no formato antigo (`inicio`).
    chapters: list = []
    versao_da_fala: str = ""


@router.post("/corte/{corte_id}/meta/importar", response_model=MensagemResponse)
async def importar_meta(
    corte_id: str, body: ImportarMetaRequest, db: AsyncSession = Depends(get_db)
):
    """Importa metadados gerados por IA externa e salva."""
    try:
        await MetadadosService.substituir_resultado_meta(corte_id, body.model_dump())
        return {"message": "Metadados importados com sucesso"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise erro_interno(e) from e


@router.get(
    "/corte/{corte_id}/prompt-thumbnail/prompt", response_model=esquemas.PromptManualResponse
)
async def exportar_prompt_thumbnail(corte_id: str, db: AsyncSession = Depends(get_db)):
    """Retorna o prompt de geração de thumbnail sem chamar a IA."""
    try:
        return await MetadadosService.montar_prompt_thumbnail_externo(corte_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise erro_interno(e) from e


@router.get(
    "/corte/{corte_id}/thumbnail-agent/prompt", response_model=esquemas.PromptManualResponse
)
async def exportar_prompt_thumbnail_agente(corte_id: str, db: AsyncSession = Depends(get_db)):
    """Retorna o prompt para o GPT capista gerar thumbnails diretamente."""
    try:
        return await MetadadosService.montar_prompt_thumbnail_agente(corte_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise erro_interno(e) from e


@router.get(
    "/corte/{corte_id}/thumbnail-agent-livre/prompt", response_model=esquemas.PromptManualResponse
)
async def exportar_prompt_thumbnail_agente_livre(corte_id: str, db: AsyncSession = Depends(get_db)):
    """Variante permissiva do prompt para o GPT capista: libera composicao e texto."""
    try:
        return await MetadadosService.montar_prompt_thumbnail_agente_livre(corte_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise erro_interno(e) from e


class ImportarPromptThumbnailRequest(BaseModel):
    prompt_thumbnail: str
    personagens_identificados: list | None = None
    cenario_factual: str | None = None


@router.post("/corte/{corte_id}/prompt-thumbnail/importar", response_model=MensagemResponse)
async def importar_prompt_thumbnail(
    corte_id: str, body: ImportarPromptThumbnailRequest, db: AsyncSession = Depends(get_db)
):
    """Importa prompt de thumbnail gerado por IA externa e salva."""
    try:
        await MetadadosService.importar_prompt_thumbnail(corte_id, body.prompt_thumbnail)
        return {"message": "Prompt de thumbnail importado com sucesso"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise erro_interno(e) from e


@router.post("/corte/{corte_id}/aplicar-moldura", response_model=esquemas.MolduraAplicadaResponse)
async def aplicar_moldura_thumbnail(corte_id: str, db: AsyncSession = Depends(get_db)):
    """Cola a moldura do canal na capa que já está publicada.

    Capas novas já saem emolduradas; este endpoint existe para as do acervo,
    para as que entraram antes da moldura existir, e para reaplicar depois de
    trocar o PNG. Clicar duas vezes não empilha moldura.
    """
    try:
        return await ThumbnailService.aplicar_moldura(corte_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise erro_interno(e) from e


@router.post("/corte/{corte_id}/comprimir-thumbnail", response_model=MensagemResponse)
async def comprimir_thumbnail_manual(corte_id: str, db: AsyncSession = Depends(get_db)):
    """Comprime manualmente a thumbnail se ela exceder 2MB e salva sob a antiga."""
    try:
        resultado = await ThumbnailService.comprimir_manual(corte_id)
        return resultado
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise erro_interno(e) from e


@router.delete("/corte/{corte_id}/thumbnail", response_model=esquemas.ThumbnailRemovidaResponse)
async def remover_thumbnail(corte_id: str, db: AsyncSession = Depends(get_db)):
    """Remove a thumbnail atual do corte (arquivo + caminho no metadado)."""
    try:
        return await ThumbnailService.remover(corte_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise erro_interno(e) from e
