"""O log detalhado da geração do bruto (`DEBUG_gerar_bruto.log`), quando ligado.

Saiu do `export.py` na D-1330: só escreve o que a esteira já decidiu.
"""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def registrar_segmentos(
    log_path: Path,
    corte_id: str,
    intervalo: tuple[float, float, float | None],
    desvios: list[dict],
    desvios_mesclados: list[dict],
    segmentos: list[tuple[float, float]],
) -> None:
    inicio_seg, fim_seg, duracao_video = intervalo
    debug_log = (
        f"================================================================================\n"
        f"[GERAR_BRUTO DEBUG] Corte: {corte_id}\n"
        f"Corte range: {inicio_seg}s -> {fim_seg}s  (duracao_video={duracao_video}s)\n"
        f"Total de {len(desvios)} desvios brutos, {len(desvios_mesclados)} após mesclar sobrepostos:\n"
    )
    for i, dv in enumerate(desvios_mesclados):
        tipo = dv.get("motivo", "???")[:60]
        debug_log += f"  [{i}] [{dv.get('inicio_seg')}s -> {dv.get('fim_seg')}s] {tipo}\n"
    debug_log += f"\nSegmentos CALCULADOS: {len(segmentos)}\n"
    for i, (seg_i, seg_f) in enumerate(segmentos):
        debug_log += f"  Seg[{i}]: [{seg_i:.3f}s -> {seg_f:.3f}s] dur={seg_f - seg_i:.3f}s\n"
    debug_log += "================================================================================"
    log_path.write_text(debug_log, encoding="utf-8")
    logger.info(debug_log)


def registrar_pipeline(pipeline, out_path: Path, log_path: Path) -> None:
    cmd_summary = " ".join(str(c) for c in pipeline.cmd)
    files_summary = "\n".join(
        f"  - {p}  ({len(c.encode('utf-8'))} bytes)" for p, c in pipeline.files.items()
    )
    detail = (
        f"\n[PIPELINE DEBUG]\n"
        f"out_path: {out_path}\n"
        f"tmp_dir: {pipeline.tmp_dir}\n"
        f"arquivos auxiliares ({len(pipeline.files)}):\n{files_summary}\n"
        f"cmd dispatched: {cmd_summary}\n"
    )
    logger.info(detail)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(detail)
