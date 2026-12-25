"""O "Refazer transcrição" de uma live já baixada (D-444, D-1286).

Saiu da rota quando ganhou a saída da transcrição no computador (RN-49): a legenda
do YouTube que falta, vem sem fala ou é bloqueada não responde mais 400 se o vídeo
está no disco e o faster-whisper instalado — a transcrição segue em segundo plano
e a resposta diz isso.
"""

import json

from app.domain.projeto.transcricao_utils import TranscricaoIndisponivelError
from app.models import Projeto, StatusProjeto
from app.services import transcricao_em_segundo_plano
from app.services.ciclo_de_vida import mudar_projeto
from app.services.corte import CorteService
from app.services.ingestao import IngestaoService
from app.services.registro_da_cadeia import continuar_depois_da_transcricao
from sqlalchemy.ext.asyncio import AsyncSession


async def refazer_transcricao_da_live(projeto: Projeto, db: AsyncSession) -> dict:
    """Baixa a legenda de novo, grava e sincroniza os cortes (D-652).

    Sem legenda que sirva, dispara a transcrição no computador e responde na hora;
    sem como transcrever, levanta `TranscricaoIndisponivelError` com o motivo.
    """
    try:
        transcricao = await IngestaoService._extrair_legenda(
            projeto.id,
            projeto.youtube_url,
            projeto.arquivo_video_path,
            legenda_offset_ms=projeto.legenda_offset_ms,
        )
    except TranscricaoIndisponivelError as motivo:
        if not transcricao_em_segundo_plano.iniciar(projeto.id, projeto.arquivo_video_path, motivo):
            raise
        return {
            "message": f"{motivo} {transcricao_em_segundo_plano.COMECOU}",
            "total_cortes_sincronizados": 0,
            "transcrevendo_no_computador": True,
        }

    projeto.transcricao_raw = json.dumps(transcricao, ensure_ascii=False)
    # RN-02 (D-444): a ingestão para em `erro` quando o YouTube ainda não publicou a
    # legenda. Conseguir a transcrição agora é justamente o que faltava — sem esta
    # virada o projeto ficaria preso no erro para sempre.
    estava_em_erro = projeto.status == StatusProjeto.ERRO
    if estava_em_erro:
        mudar_projeto(projeto, StatusProjeto.PRONTO, origem="reanalisar/refazer-transcricao")
        projeto.erro_msg = ""
    await db.commit()

    total = await CorteService.sincronizar_transcricao_do_projeto(projeto.id, db)
    if estava_em_erro:
        # RN-61: a transcrição era o que segurava a cadeia. A live que já tinha passado
        # dela só troca a transcrição: refazê-la não é pedir outra análise.
        await continuar_depois_da_transcricao(projeto.id)
    return {"message": "Transcrição atualizada com sucesso.", "total_cortes_sincronizados": total}
