import asyncio
import json
import shutil
from pathlib import Path

from app.core.channel_paths import projetos_dir, resolver_do_projeto
from app.database import AsyncSessionLocal
from app.domain.compartilhado.erros import NaoEncontrado, PedidoInvalido
from app.models import Corte, Projeto
from app.services import passagens, sincronia_das_passagens, videos_das_passagens
from app.services.ciclo_de_vida import exigir_live_do_youtube
from app.services.corte import CorteService
from app.services.ingestao import IngestaoService
from app.services.media_retention import MediaRetentionService
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession


async def _carregar_projeto(db: AsyncSession, projeto_id: str) -> Projeto:
    projeto = await db.get(Projeto, projeto_id)
    if not projeto:
        raise NaoEncontrado("Projeto não encontrado")
    return projeto


async def _ressincronizar_cortes(projeto_id: str) -> int:
    # Sessão sem `begin`: o lote faz um commit por corte, para um não derrubar os outros.
    async with AsyncSessionLocal() as db:
        return await CorteService.sincronizar_transcricao_do_projeto(projeto_id, db)


async def _guardar_o_video_das_passagens(
    projeto: Projeto, db: AsyncSession
) -> set[videos_das_passagens.PedacoDaLive]:
    """Antes de a live ser apagada, o que foi guardado para um tema vira arquivo próprio.

    Volta com a escrita do banco presa, até o commit de quem chamou: entre a última
    leitura e a remoção do projeto, ninguém guarda uma passagem que ficaria sem vídeo,
    nem a IA que responde atrasada grava cortes que ficariam sem dono.
    """
    guardados: set[videos_das_passagens.PedacoDaLive] = set()
    # Relê até não haver novidade: o operador pode guardar mais uma enquanto a cópia corre.
    while novos := (atuais := await _pedacos_com_a_escrita_presa(projeto, db)) - guardados:
        # Solta durante a cópia, que demora: o resto do app também grava.
        await db.commit()
        original = await ProjetoService.obter_video_proxy_path(projeto.id, db)
        if original is not None:
            await videos_das_passagens.copiar(novos, original)
        guardados |= novos
    # E pode ter tirado uma do tema nesse meio-tempo: a cópia dela não é de ninguém.
    for tirado in guardados - atuais:
        await videos_das_passagens.soltar_se_ninguem_usa(tirado, db)
    return atuais


async def _pedacos_com_a_escrita_presa(
    projeto: Projeto, db: AsyncSession
) -> set[videos_das_passagens.PedacoDaLive]:
    # O SQLite só tem uma escrita por vez, e um UPDATE que não muda nada já a prende.
    await db.execute(
        update(Projeto)
        .where(Projeto.id == projeto.id)
        .values(atualizado_em=Projeto.atualizado_em)
        .execution_options(synchronize_session=False)
    )
    return await videos_das_passagens.pedacos_da_live(projeto, db)


class ProjetoService:
    @staticmethod
    async def prever_passagens(projeto_id: str) -> videos_das_passagens.PrevisaoDasPassagens:
        """O que fica desta live se ela for removida, para o operador saber antes. RN-15."""
        async with AsyncSessionLocal() as db:
            projeto = await _carregar_projeto(db, projeto_id)
            pedacos = await videos_das_passagens.pedacos_da_live(projeto, db)
            original = await ProjetoService.obter_video_proxy_path(projeto_id, db)
        return await videos_das_passagens.prever(pedacos, original)

    @staticmethod
    async def atualizar_transcricao(projeto_id: str, transcricao: object) -> int:
        """Grava a transcrição da live e, só depois, a copia para os cortes (D-1039).

        A ordem é o que mantém os dois coerentes: pendente na sessão do lote, a
        transcrição sumia no primeiro `rollback`, e os cortes seguintes gravavam um
        texto que o projeto não tinha. Devolve quantos cortes foram sincronizados.
        """
        # Gravada antes do lote, uma transcrição sem forma de lista ficaria no projeto.
        if not isinstance(transcricao, list):
            raise PedidoInvalido("Campo 'transcricao' precisa ser uma lista")

        async with AsyncSessionLocal() as db, db.begin():
            projeto = await _carregar_projeto(db, projeto_id)
            projeto.transcricao_raw = json.dumps(transcricao, ensure_ascii=False)

        return await _ressincronizar_cortes(projeto_id)

    @staticmethod
    async def atualizar_sincronia_da_legenda(projeto_id: str, offset_ms: int) -> int:
        """Baixa a legenda com o offset novo, grava os dois e sincroniza os cortes (D-1039).

        O download acontece sem sessão aberta (ADR-0016). Se a legenda não vier, nem o
        offset muda. Devolve quantos cortes foram sincronizados.
        """
        async with AsyncSessionLocal() as db:
            projeto = exigir_live_do_youtube(await _carregar_projeto(db, projeto_id))
            # O caminho parte do id que o banco devolveu, nunca do que veio na URL.
            id_do_banco = projeto.id
            youtube_url, video_path = projeto.youtube_url, projeto.arquivo_video_path

        if not (projetos_dir() / id_do_banco).exists():
            raise RuntimeError("Diretório do projeto não encontrado")

        transcricao = await IngestaoService._extrair_legenda(
            id_do_banco, youtube_url, video_path, legenda_offset_ms=offset_ms
        )

        async with AsyncSessionLocal() as db, db.begin():
            projeto = await _carregar_projeto(db, projeto_id)
            projeto.legenda_offset_ms = offset_ms
            projeto.transcricao_raw = json.dumps(transcricao, ensure_ascii=False)

        return await _ressincronizar_cortes(projeto_id)

    @staticmethod
    async def remover_projeto(projeto_id: str, db: AsyncSession) -> bool:
        """Remove a live do app; o vídeo do que foi guardado para um tema fica. RN-15."""
        projeto = await db.get(Projeto, projeto_id)
        if not projeto:
            return False
        # Como no Limpar: levanta se alguma cópia falhar, e aí nada é removido.
        pedacos = await _guardar_o_video_das_passagens(projeto, db)
        if pedacos:
            # Na mesma transação que apaga o projeto, o último lugar de onde isto sai.
            video_ids = {p.video_id for p in pedacos}
            await passagens.preencher_titulo_da_live(db, video_ids, projeto.titulo_live or "")
            await sincronia_das_passagens.levar_da_live(db, video_ids, projeto.sincronia_da_live)
        montagem = projeto.montagem
        removido = await ProjetoService.deletar_projeto(projeto_id, db)
        if montagem:
            await videos_das_passagens.soltar_as_do_video(montagem, db)
        return removido

    @staticmethod
    async def deletar_projeto(projeto_id: str, db: AsyncSession) -> bool:
        """Só apaga: quem atende o operador é o `remover_projeto`, que copia antes."""
        projeto = await db.get(Projeto, projeto_id)
        if not projeto:
            return False

        await db.delete(projeto)
        await db.commit()

        projeto_dir = projetos_dir() / projeto_id
        if projeto_dir.exists():
            # D-645: a pasta de um projeto tem dezenas de GB. Apagar no event loop
            # congela TODAS as telas até o disco terminar.
            await asyncio.to_thread(shutil.rmtree, projeto_dir, ignore_errors=True)

        return True

    @staticmethod
    async def limpar_arquivos_projeto(
        projeto_id: str, db: AsyncSession, *, limpar_brutos_fire: bool = False
    ) -> dict | None:
        projeto = await db.get(Projeto, projeto_id)
        if not projeto:
            return None

        projeto_dir = projetos_dir() / projeto_id
        if not projeto_dir.exists():
            return {
                "message": "Nenhum arquivo encontrado para remover.",
                "liberado_mb": 0,
                "removidos": [],
            }

        result = await db.execute(select(Corte).where(Corte.projeto_id == projeto_id))
        cortes = list(result.scalars().all())
        # RN-15: levanta se alguma cópia falhar, e aí nada é apagado.
        await _guardar_o_video_das_passagens(projeto, db)
        # Solta a escrita: apagar pode levar segundos, e o resto do app também grava.
        await db.commit()
        # D-645: varre a árvore do projeto (rglob) e apaga mídia — fora do loop.
        report = await asyncio.to_thread(
            MediaRetentionService.limpar_projeto,
            projeto,
            cortes,
            preservar_brutos_fire=not limpar_brutos_fire,
        )

        projeto.arquivos_limpos = not report.pulados and not report.erros
        await db.commit()

        response = report.to_dict()
        response["message"] = f"{report.liberado_mb} MB liberados."
        # Relê: a passagem guardada enquanto se apagava ficou só com a fala, e a tela diz.
        pedacos = await videos_das_passagens.pedacos_da_live(projeto, db)
        com_video, ocupados = await videos_das_passagens.bytes_ocupados(pedacos)
        response["passagens_com_video"] = com_video
        response["passagens_sem_video"] = len(pedacos) - com_video
        response["passagens_mb"] = round(ocupados / 1_000_000, 1)
        return response

    @staticmethod
    async def obter_video_proxy_path(projeto_id: str, db: AsyncSession) -> Path | None:
        projeto = await db.get(Projeto, projeto_id)
        if not projeto:
            return None

        if projeto.arquivo_video_path:
            # Re-ancora no canal ATIVO (D-172): tolera path stale gravado no banco.
            resolvido = resolver_do_projeto(projeto.arquivo_video_path, projeto.id)
            if resolvido.exists():
                return resolvido

        base_path = projetos_dir() / projeto_id / "video.mkv"
        if base_path.exists():
            return base_path

        for ext in [".mp4", ".webm", ".mov"]:
            candidate = base_path.with_suffix(ext)
            if candidate.exists():
                return candidate

        return None
