"""Composição de overlays transparentes (Remotion) sobre o vídeo tratado e o
encode final para YouTube. Funções puras que retornam list[str].
"""

from pathlib import Path

from app.infrastructure.render.ffmpeg_basic import FILTRO_AUDIO_SEM_LACUNAS
from app.infrastructure.render.ffmpeg_common import (
    _CANVAS_NORMALIZE,
    _ffmpeg_decode_thread_args,
    _ffmpeg_filter_thread_args,
    _resolve_filter_arg,
)
from app.infrastructure.render.video_encoder import (
    VideoEncoder,
    argumentos_async_depth,
    argumentos_codec,
)


def _na_taxa(fps: int) -> str:
    """Leva a imagem à taxa do vídeo final, quadro a quadro pelo tempo.

    Só com `-r`, o ffmpeg passa a live de 60 fps para 30 guardando os quadros 0, 1, 2 e 3
    antes de começar a pular: a imagem sai uns 50 ms atrás da voz até o fim. Este filtro
    guarda 0, 2, 4, 6. Em live de 30 fps, nada muda.
    """
    return f"fps={fps}:start_time=0"


def build_overlay_filter_string(
    overlays: list[dict],
    *,
    fps: int | None = None,
) -> str:
    """Gera filter_complex para compor N overlays sobre o vídeo base.

    Cada overlay dict deve ter: index (int), start_sec (float), end_sec (float).
    O index corresponde ao input FFmpeg (1-indexed, pois 0 é o vídeo base).
    Com `fps`, a base chega às cenas já nessa taxa: em live de 60 fps, metade da composição.
    """
    if not overlays:
        return ""

    # Overlays Remotion são sempre 1920x1080; a base precisa estar no mesmo
    # canvas (I-036) — para graded já 1080p o scale é passthrough.
    parts: list[str] = [f"[0:v]{_CANVAS_NORMALIZE},format=rgba[v_base]"]
    # Encadeia overlays: [v_base] -> [v1] -> [v2] -> ... -> [vout]
    prev_label = "[v_base]"
    if fps is not None:
        parts.append(f"[v_base]{_na_taxa(fps)}[v_na_taxa]")
        prev_label = "[v_na_taxa]"
    for i, ov in enumerate(overlays):
        idx = ov["index"]
        # Alinha PTS do overlay com o tempo de início no vídeo base.
        # Sem isso, o overlay 'acaba' antes do tempo habilitado se for curto.
        shifted_label = f"[ov{idx}]"
        parts.append(
            f"[{idx}:v]format=rgba,setpts=PTS-STARTPTS+{ov['start_sec']:.3f}/TB{shifted_label}"
        )

        out_label = f"[v{i + 1}]"
        enable = f"between(t,{ov['start_sec']:.3f},{ov['end_sec']:.3f})"
        # eof_action=pass garante que se o overlay terminar, o fundo continua
        parts.append(
            f"{prev_label}{shifted_label}overlay=enable='{enable}':x=0:y=0:eof_action=pass:format=auto{out_label}"
        )
        prev_label = out_label

    parts.append(f"{prev_label}format=nv12[vout]")
    return "; ".join(parts)


# RN-34: o AAC passa do que o loudnorm entrega. O alvo fica abaixo do teto de
# -1 dBTP do boletim para sobrar margem, e os 256k contêm o estouro do codificador.
# O `asetpts` refaz o relógio pela contagem de amostras, que está certa: ao esvaziar o que
# guardava, o loudnorm carimba até 99 ms adiante e a voz atrasa nos últimos 3 s. Vale porque
# o que entra já é contínuo (`FILTRO_AUDIO_SEM_LACUNAS`).
_LOUDNORM_YOUTUBE = "loudnorm=I=-14:TP=-1.5:LRA=11,asetpts=N/SR/TB"
_BITRATE_DO_AUDIO_FINAL = "256k"


def build_compose_and_encode_cmd(  # noqa: PLR0913 — construtor de comando FFmpeg: cada argumento é uma dimensão do comando, todos por nome
    video_path: Path,
    overlay_paths: list[Path],
    overlay_timings: list[dict],
    output_path: Path,
    *,
    bitrate: str = "8M",
    max_bitrate: str = "10M",
    buf_size: str = "16M",
    fps: int = 30,
    normalize_audio: bool = True,
    encoder: VideoEncoder = VideoEncoder.QSV,
) -> list[str]:
    """Composição de overlays + encode final em UMA única passada FFmpeg.

    Substitui o par `build_overlay_composition_cmd` → `build_final_encode_cmd`
    do pipeline antigo (que escrevia um `clip_composed.mp4` intermediário e
    o re-encodava). Tira um ciclo inteiro de compressão lossy — economia de
    ~30-50% de tempo e menos perda de qualidade.

    Fonte do vídeo: `video_path` (já com a grade aplicada).
    Fontes de overlay: cada `overlay_paths[i]` é uma camada transparente
    com timing controlado por `overlay_timings[i].start_sec/end_sec`.

    Áudio: copiado da fonte (não dos overlays) e re-encodado com loudnorm
    LUFS-14 quando `normalize_audio=True` — o programa inteiro fica visível
    para o filtro, então o ganho é calculado corretamente.

    Quando não há overlays, faz só o encode final (mesmo resultado do
    builder antigo, sem o overhead do filter_complex).

    Exemplo:
        >>> cmd = build_compose_and_encode_cmd(
        ...     Path("graded.mp4"),
        ...     [Path("ov1.mov")],
        ...     [{"start_sec": 10.0, "end_sec": 15.0}],
        ...     Path("final.mp4"),
        ... )
        >>> "h264_qsv" in cmd and "+faststart" in cmd
        True
    """
    cmd = ["ffmpeg", "-y", "-nostdin", *_ffmpeg_decode_thread_args(), "-i", str(video_path)]

    for ov_path in overlay_paths:
        cmd += _build_overlay_input_args(ov_path)

    encode_args = _build_youtube_encode_args(
        bitrate=bitrate, max_bitrate=max_bitrate, buf_size=buf_size, fps=fps, encoder=encoder
    )
    audio_args = _build_audio_args(normalize=normalize_audio)

    if not overlay_paths:
        cmd += [
            "-vf",
            _na_taxa(fps),
            "-map",
            "0:v",
            "-map",
            "0:a?",
            *encode_args,
            *audio_args,
            "-movflags",
            "+faststart",
            str(output_path),
        ]
        return cmd

    indexed_overlays = [
        {"index": i + 1, "start_sec": t["start_sec"], "end_sec": t["end_sec"]}
        for i, t in enumerate(overlay_timings)
    ]
    filter_str = build_overlay_filter_string(indexed_overlays, fps=fps)
    filter_arg = _resolve_filter_arg(filter_str, output_path.parent)

    cmd += [
        *_ffmpeg_filter_thread_args(),
        *filter_arg,
        "-map",
        "[vout]",
        "-map",
        "0:a?",
        *encode_args,
        *audio_args,
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    return cmd


def _build_overlay_input_args(overlay_path: Path) -> list[str]:
    """Input args for transparent overlays.

    Prefixa um teto de threads de decode: overlays ProRes 4444/VP9 com alpha
    decodificam para frames grandes e, sem limite, cada decoder usa ncpu
    threads — cada uma com seu buffer. Esse é um dos maiores contribuintes do
    pico de RAM no compose final (vários overlays decodificando em paralelo).
    """
    threads = _ffmpeg_decode_thread_args()
    if overlay_path.suffix.lower() == ".webm":
        return [*threads, "-c:v", "libvpx-vp9", "-i", str(overlay_path)]
    return [*threads, "-i", str(overlay_path)]


def _build_youtube_encode_args(
    *,
    bitrate: str,
    max_bitrate: str,
    buf_size: str,
    fps: int,
    encoder: VideoEncoder = VideoEncoder.QSV,
) -> list[str]:
    """Flags de encode H.264/QSV otimizadas para YouTube. Reusado por compose+encode e final-only."""
    return [
        *argumentos_codec(encoder, preset="fast"),
        "-b:v",
        bitrate,
        "-maxrate",
        max_bitrate,
        "-bufsize",
        buf_size,
        "-g",
        "60",
        "-bf",
        "0",
        # -async_depth 1: menos surfaces QSV em voo = menor pico de RAM/GPU,
        # somando ao teto de threads de decode/filtro no compose final (D-065).
        *argumentos_async_depth(encoder),
        "-fps_mode",
        "cfr",
        "-r",
        str(fps),
        "-pix_fmt",
        "nv12",
    ]


def _build_audio_args(*, normalize: bool) -> list[str]:
    """AAC-LC 256k 48k + loudnorm opcional para YouTube/podcast (RN-34)."""
    args = ["-c:a", "aac", "-b:a", _BITRATE_DO_AUDIO_FINAL, "-ar", "48000"]
    if normalize:
        # Primeiro as lacunas: o ganho não as fecha, e o player que ignora os carimbos
        # toca o áudio colado e adianta a voz.
        args += ["-af", f"{FILTRO_AUDIO_SEM_LACUNAS},{_LOUDNORM_YOUTUBE}"]
    return args
