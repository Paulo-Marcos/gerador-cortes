"""Quanto esperar o worker pelo bruto (D-1330).

O bruto fala com o worker pelos arquivos da fila, fora do `RemotionWorkerQueue`, e tinha
um prazo só: 10 minutos desde a entrada na fila. Isso misturava três coisas. Worker que
não dá sinal, vez dos outros na fila e o próprio bruto rodando têm agora relógios
separados, e a mensagem diz qual deles estourou.
"""

import asyncio
from pathlib import Path

from app.infrastructure.worker_queue import teto_da_espera_na_fila_seg


async def esperar_o_bruto(
    fila_dir: Path,
    job_id: str,
    *,
    duracao_seg: float,
    sem_sinal_seg: float,
    intervalo_seg: float,
) -> str | None:
    """Espera a resposta de `job_id`. `None` quando ela chegou; senão, por que desistiu.

    - `sem_sinal_seg`: com o worker sem rodar nada, é o tempo até dá-lo por parado.
    - `duracao_seg`: a do bruto. Rodando, ele tem esse tempo (e nunca menos que
      `sem_sinal_seg`): mais lento que o próprio vídeo, travou.
    """
    resposta, inicio = fila_dir / f"res_{job_id}.json", fila_dir / f"ack_{job_id}.json"
    prazo_rodando = max(sem_sinal_seg, duracao_seg)
    sem_sinal = na_fila = rodando = 0.0
    while not resposta.exists():
        if inicio.exists():
            if rodando >= prazo_rodando:
                return (
                    "Timeout: Native Worker não terminou o bruto em "
                    f"{prazo_rodando / 60:.0f} minutos."
                )
            rodando += intervalo_seg
        elif any(fila_dir.glob("ack_*.json")):
            if na_fila >= teto_da_espera_na_fila_seg():
                return "Timeout: o bruto não saiu da fila do worker a tempo."
            na_fila += intervalo_seg
        else:
            if sem_sinal >= sem_sinal_seg:
                return f"Timeout: Native Worker não respondeu em {sem_sinal_seg / 60:.0f} minutos."
            sem_sinal += intervalo_seg
        await asyncio.sleep(intervalo_seg)
    return None
