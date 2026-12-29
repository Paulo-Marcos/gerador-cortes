"""O que o status da exportação lê de cada corte (D-1341).

A tela repete essa rota a cada 8 s. Só o que ela mostra sai do banco: sem as
transcrições, e sem as relações `selectin`, que a rota já busca numa consulta só
(D-651). Ler outra coluna levanta erro, em vez de voltar a pesar calado.
"""

from app.models import Corte
from sqlalchemy.orm import load_only, raiseload

COLUNAS_DO_STATUS = (
    load_only(
        Corte.id,
        Corte.projeto_id,
        Corte.numero,
        Corte.titulo_proposto,
        Corte.arquivo_clip_path,
        Corte.youtube_video_id,
        Corte.youtube_url_publicado,
        Corte.youtube_scheduled_at,
        Corte.youtube_envio_iniciado_em,
        # RN-74: de que trechos é o bruto, quando o vídeo pronto não tem registro.
        Corte.layout_na_live,
        Corte.cenas_remotion,
        Corte.cenas_validadas,
        Corte.tiktok_publicado_em,
        raiseload=True,
    ),
    raiseload(Corte.metadado),
    raiseload(Corte.snapshot),
)
