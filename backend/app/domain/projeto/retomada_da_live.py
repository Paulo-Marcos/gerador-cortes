"""De onde a live em erro recomeça (D-1308).

O status `erro` não guarda onde a live falhou: o download (ingestão), a
transcrição (reinício do app ou cancelamento, D-1287 e D-1292) e a análise caem
todos nele. O "Reiniciar falhados" da Biblioteca só sabia baixar de novo, e por
isso só pegava a live sem vídeo: a que falhou depois ficava presa.

A regra lê o que a live já guarda e recomeça do ativo mais adiantado. A
transcrição com fala (RN-47) basta para a análise, mesmo com a mídia já limpa; o vídeo no disco
basta para transcrever; sem nenhum dos dois, só resta baixar. Assim nada caro se
refaz à toa: nem o download de horas, nem a transcrição de dezenas de minutos.
"""

import json
from enum import StrEnum

from app.domain.projeto.legenda_com_fala import tem_fala


class EtapaDaRetomada(StrEnum):
    BAIXAR = "baixar"
    TRANSCREVER = "transcrever"
    ANALISAR = "analisar"
    # Só do vídeo montado com passagens, que não passa pelas outras (RN-69).
    MONTAR = "montar"


def tem_transcricao_gravada(transcricao_raw: str | None) -> bool:
    """Se há transcrição com fala gravada. A ingestão grava `[]` junto com o vídeo
    antes de transcrever no computador (RN-49): isso ainda não é transcrição."""
    texto = (transcricao_raw or "").strip()
    if not texto:
        return False
    try:
        return json.loads(texto) != []
    except ValueError:
        return True


def tem_transcricao_com_fala(transcricao_raw: str | None) -> bool:
    """Se a transcrição gravada serve para a análise. Legenda sem fala (RN-47) não
    serve: reiniciar por ela mandaria o mesmo ruído para a IA."""
    if not tem_transcricao_gravada(transcricao_raw):
        return False
    try:
        falas = json.loads(transcricao_raw or "")
    except ValueError:
        return False
    return isinstance(falas, list) and tem_fala(falas)


def escolher_etapa_da_retomada(
    *, tem_transcricao: bool, tem_video_no_disco: bool
) -> EtapaDaRetomada:
    """A etapa de onde a live em erro recomeça, pelo ativo mais adiantado que guarda."""
    if tem_transcricao:
        return EtapaDaRetomada.ANALISAR
    if tem_video_no_disco:
        return EtapaDaRetomada.TRANSCREVER
    return EtapaDaRetomada.BAIXAR
