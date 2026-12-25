r"""Pipeline de geração do vídeo bruto multi-segmento.

Estratégia única: cada segmento marcado pelos desvios é cortado individualmente
(`-c:v libx264 -c:a pcm_s16le`) e depois todos são concatenados via concat
demuxer com flags do **LosslessCut**, validado em produção juntando 79
segmentos em <10s sem drift.

## Histórico (por que esse caminho)

Várias abordagens foram testadas e descartadas:

1. **filter_complex multi-trim + `-ss/-copyts`**: gerava MKV com metadata
   corrompido (ffprobe N/A, player mostrando 3h30 onde deveriam ser 7min).
2. **Concat demuxer + `-c copy`** (sem flags do muxer matroska):
   funcionava, mas tinha drift cumulativo de ~2s a cada 80 parts.
3. **MPEG-TS + concat protocol**: requer h264+AAC nos parts e perdia
   sample accuracy.
4. **filter_complex single-call sem `-ss`**: preciso mas muito lento
   (decodifica do começo do vídeo).
5. **Concat demuxer + re-encode**: lento e introduzia perda visual.

A abordagem atual (LosslessCut-style) é a **única** que entrega:
- Per-segment com PTS contíguo e vídeo ancorado em 0 (`-fps_mode cfr` +
  `-fflags +genpts` + `-avoid_negative_ts make_zero`)
- Concat sem re-encode (`-c:0 copy` por índice, não por tipo)
- Flags defensivas do muxer matroska (`-default_mode infer_no_subs`,
  `-ignore_unknown`, `-disposition:N default`)
- Output sample-exato (709.343s reais para 80 segmentos somando 708.127s
  intended — drift dentro de 1.5s, distribuído como frames extras de
  fim-de-segmento, sem gaps perceptíveis).

## Trilhas: os trechos cortados ao mesmo tempo

Com ``trilhas > 1``, os cortes se dividem em N ``.bat`` que rodam juntos, e o concat
espera todos. Continua sendo UM job do worker, da categoria exclusiva: nada roda ao
lado dele, então o paralelismo não soma com o do portão de render (ADR-0014). Cada
part sai do mesmo comando, byte a byte, e a ordem é a da concat list.
"""

from dataclasses import dataclass
from pathlib import Path

from app.domain.compartilhado.time_convert import seg_to_hms

# ─────────────────────────────────────────────────────────────────────────────
# Resultado da construção do pipeline
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class BrutoPipeline:
    """Artefatos pra disparar a geração do bruto.

    - ``files``: mapa de path absoluto → conteúdo dos arquivos auxiliares
      (.bat + concat list).  O caller é responsável por escrevê-los no disco.
    - ``cmd``: comando final a executar via Native Worker.  Sempre
      ``["cmd", "/c", "<job.bat>"]`` — o .bat encapsula todos os ffmpegs
      por-segmento + o concat final.
    - ``tmp_dir``: diretório onde os parts intermediários (.mkv) são
      gerados.  Pode ser limpo após a geração.
    """

    files: dict[Path, str]
    cmd: list[str]
    tmp_dir: Path


@dataclass(frozen=True)
class RemendoDaWebcam:
    """A webcam atrasada em relação à voz, corrigida ao cortar cada part (D-1330).

    - ``caixa_px``: (x, y, largura, altura) da webcam no quadro da fonte, em pixels pares.
    - ``atrasos_ms``: um por segmento, na mesma ordem. Positivo: imagem atrasada, e a
      webcam vem do quadro de ``t + atraso``. Zero: a part sai como sempre saiu.
    """

    caixa_px: tuple[int, int, int, int]
    atrasos_ms: tuple[int, ...]


# ─────────────────────────────────────────────────────────────────────────────
# Helpers (puros, sem side-effects)
# ─────────────────────────────────────────────────────────────────────────────


_BAT_HEADER = ["@echo off", "chcp 65001 >nul", "setlocal"]
_BAT_CHECK = "if %errorlevel% neq 0 exit /b %errorlevel%"
_BAT_FOOTER = "exit /b %errorlevel%"
_NOME_DA_TRILHA = "job_bruto_trilha_{}.bat"
_MARCAS_DAS_TRILHAS = "trilha*"


def _bat_for(commands: list[str]) -> str:
    """Empacota uma lista de comandos ffmpeg num script .bat windows-safe.

    Cada comando intermediário tem um check de errorlevel que aborta o
    script ao primeiro erro — evita continuar com parts corrompidos.
    """
    lines = list(_BAT_HEADER)
    for cmd in commands[:-1]:
        lines.append(cmd)
        lines.append(_BAT_CHECK)
    lines.append(commands[-1])
    lines.append(_BAT_FOOTER)
    return "\n".join(lines)


def _per_segment_cmd(video_path: Path, seg_i: float, seg_f: float, out_path: Path) -> str:
    """Cmd de corte de um segmento individual.

    Flags-chave:

    - ``-fflags +genpts``: regenera PTSes ausentes.  Defesa em profundidade —
      NÃO resolve sozinho o part que nasce com ``v_start=0.033`` (ver
      `-fps_mode cfr` abaixo): ali os PTSes existem e estão corretos, então
      não há o que sintetizar.
    - ``-ss SEG_I -i video -t DUR``: fast seek + duração exata.
    - ``-c:v libx264 -preset ultrafast``: re-encode necessário porque
      `-c copy` não consegue cortar em pontos não-keyframe.
    - ``-fps_mode cfr``: ancora o vídeo do part na grade de frames a partir de
      0 (D-449).  O `-ss` corta o áudio no instante EXATO pedido, mas o vídeo
      só tem frame a cada 1/fps — em ~40% dos parts o primeiro frame caía em
      0.033 enquanto o áudio começava em 0.000.  O `make_zero` zera o menor
      dos dois (o áudio) e o vídeo ficava 1 frame atrasado DENTRO do part; o
      concat preservava esse vão e a grade (CFR estrito) depois o colapsava,
      encolhendo o vídeo enquanto o áudio seguia contínuo → dessincronia
      progressiva, proporcional ao número de parts (~1,5s em 116 parts).
      Com `cfr` os dois streams nascem em 0.000 e a contagem de frames fecha
      exata; o custo é ≤1 frame de deslocamento por part, LIMITADO e não
      acumulativo.
    - ``-c:a pcm_s16le``: áudio lossless **sem** priming samples (AAC adicionaria
      ~21ms a cada part, acumulando 1-2s em 80 parts).  PCM é convertido pra
      formato final no pipeline de pós-produção.
    - ``-avoid_negative_ts make_zero``: força o primeiro frame a ter DTS=0,
      defesa em profundidade junto com `-fflags +genpts`.
    """
    duracao = seg_f - seg_i
    return (
        f"ffmpeg -y -nostdin -fflags +genpts "
        f'-ss {seg_to_hms(seg_i)} -i "{video_path}" '
        f"-t {seg_to_hms(duracao)} "
        f"-c:v libx264 -preset ultrafast -fps_mode cfr -c:a pcm_s16le "
        f"-avoid_negative_ts make_zero "
        f'"{out_path}"'
    )


# Quanto a segunda leitura começa antes: tem de já haver webcam no primeiro quadro do trecho.
_RECUO_MS = 100
# Mais que o arredondamento do MKV (1 ms por entrada) e que a diferença dos 29,97 fps
# (1,5 ms no maior atraso medido); bem menos que meio quadro a 60 fps (8,3 ms).
_FOLGA_MS = 5


def _per_segment_cmd_com_webcam_corrigida(
    video_path: Path,
    seg_i: float,
    seg_f: float,
    out_path: Path,
    caixa_px: tuple[int, int, int, int],
    atraso_ms: int,
) -> str:
    """O corte de `_per_segment_cmd`, com o retângulo da webcam lido em `t + atraso`.

    A fonte entra duas vezes. O quadro e a voz saem da primeira, intactos; da segunda,
    adiantada pelo atraso, sai só o retângulo da webcam, colado no mesmo lugar. Mover a
    voz não serviria: consertaria a webcam e estragaria a tela, que está certa.

    A segunda entrada começa ``_RECUO_MS`` antes e volta ao lugar no ``setpts``, com
    ``_FOLGA_MS`` de adianto. O MKV guarda o tempo em milissegundos inteiros: 22 quadros
    são 733,33 ms, e com 733 cravados o quadro da webcam chegava 1 ms DEPOIS do quadro que
    o esperava, em um de cada três. O overlay então repetia o anterior, ou, no começo do
    trecho, deixava passar a webcam sem correção.

    ``eof_action=pass``: no fim da live falta fonte adiantada, e aí vale o quadro original.
    """
    x, y, w, h = caixa_px
    alvo_ms = round(seg_i * 1000) + atraso_ms
    busca_ms = max(0, alvo_ms - _RECUO_MS)
    filtro = (
        f"[1:v]setpts=PTS-{(alvo_ms - busca_ms + _FOLGA_MS) / 1000:.3f}/TB,"
        f"crop={w}:{h}:{x}:{y}[webcam];"
        f"[0:v][webcam]overlay={x}:{y}:eof_action=pass[v]"
    )
    return (
        f"ffmpeg -y -nostdin "
        f'-fflags +genpts -ss {seg_to_hms(seg_i)} -i "{video_path}" '
        f'-fflags +genpts -ss {seg_to_hms(busca_ms / 1000)} -i "{video_path}" '
        f"-t {seg_to_hms(seg_f - seg_i)} "
        f'-filter_complex "{filtro}" -map "[v]" -map 0:a:0 '
        f"-c:v libx264 -preset ultrafast -fps_mode cfr -c:a pcm_s16le "
        f"-avoid_negative_ts make_zero "
        f'"{out_path}"'
    )


def _concat_cmd_losslesscut_style(concat_list_path: Path, out_path: Path) -> str:
    """Cmd de concat final, estilo LosslessCut.

    Flags-chave (validadas em produção):

    - ``-f concat -safe 0 -protocol_whitelist file,pipe,fd``: lê o concat list.
    - ``-map 0:0 -c:0 copy -disposition:0 default``: mapeia o stream 0 (vídeo)
      por **ÍNDICE** com `-c copy` e força disposition consistente.  Usar
      `-c:v copy` em vez disso pode causar problemas se algum part tiver
      mapeamento de stream diferente.
    - ``-map 0:1 -c:1 copy -disposition:1 default``: idem para áudio (stream 1).
    - ``-movflags +faststart``: move o moov atom pro início (streaming-friendly).
    - ``-default_mode infer_no_subs``: muxer matroska não tenta inferir
      defaults baseado em streams de subtítulo (que não existem aqui).
    - ``-ignore_unknown``: ignora qualquer stream desconhecido nos parts.
    - ``-f matroska``: força formato de saída explicitamente.

    **Importantemente NÃO usa**:

    - ``-fflags +genpts`` no concat (PTS já é contíguo nos parts, regenerar
      aqui pode introduzir drift).
    - ``-c:v`` / ``-c:a`` (substituídos pelos mapeamentos por índice).
    """
    return (
        f"ffmpeg -hide_banner "
        f"-f concat -safe 0 -protocol_whitelist file,pipe,fd "
        f'-i "{concat_list_path}" '
        f"-map 0:0 -c:0 copy -disposition:0 default "
        f"-map 0:1 -c:1 copy -disposition:1 default "
        f"-movflags +faststart "
        f"-default_mode infer_no_subs "
        f"-ignore_unknown "
        f"-f matroska -y "
        f'"{out_path}"'
    )


def _cmd_da_part(
    video_path: Path,
    segmento: tuple[float, float],
    part: Path,
    remendo: RemendoDaWebcam | None,
    indice: int,
) -> str:
    inicio, fim = segmento
    atraso_ms = remendo.atrasos_ms[indice] if remendo else 0
    # Webcam ADIANTADA nos primeiros instantes da live: não há fonte antes do zero.
    if not remendo or atraso_ms == 0 or inicio + atraso_ms / 1000 < 0:
        return _per_segment_cmd(video_path, inicio, fim, part)
    return _per_segment_cmd_com_webcam_corrigida(
        video_path, inicio, fim, part, remendo.caixa_px, atraso_ms
    )


def _dividir_em_trilhas(segmentos: list[tuple[float, float]], trilhas: int) -> list[list[int]]:
    """Os índices dos trechos de cada trilha, com a duração equilibrada entre elas.

    Do trecho mais longo ao mais curto, cada um vai para a trilha menos carregada: numa
    divisão por contagem, a trilha que ficasse com os longos seguraria as outras no fim.
    """
    divisao: list[list[int]] = [[] for _ in range(min(trilhas, len(segmentos)))]
    carga = [0.0] * len(divisao)
    duracao = [fim - inicio for inicio, fim in segmentos]
    for i in sorted(range(len(segmentos)), key=lambda i: -duracao[i]):
        menos_carregada = carga.index(min(carga))
        divisao[menos_carregada].append(i)
        carga[menos_carregada] += duracao[i]
    return [sorted(indices) for indices in divisao]


def _bat_da_trilha(cortes: list[str], pronta: Path, falhou: Path) -> str:
    """Os cortes de uma trilha. Avisa que acabou por arquivo, e para se outra falhou.

    ``-v error -stats``: o worker devolve só as últimas linhas do stderr (D-641), e o
    relatório normal da trilha que ainda corta empurraria para fora o erro da que caiu.
    O ``-stats`` fica: é o sinal de vida que o watchdog do worker escuta (D-440).
    """
    linhas = list(_BAT_HEADER)
    for corte in cortes:
        linhas.append(f'if exist "{falhou}" exit /b 1')
        linhas.append(corte.replace("ffmpeg ", "ffmpeg -v error -stats ", 1))
        linhas.append(f'if %errorlevel% neq 0 (type nul > "{falhou}" & exit /b 1)')
    linhas.append(f'type nul > "{pronta}"')
    return "\n".join(linhas)


def _bat_com_trilhas(prontas: list[Path], concat: str) -> str:
    """O ``.bat`` do job: solta as trilhas, espera todas e só então concatena.

    As trilhas vão num pipe porque o ``cmd`` só segue quando TODOS os lados acabam, e
    porque assim são filhas dele: o ``taskkill /T`` do cancelamento alcança todas, o que
    um ``start`` não garante. O código de saída de um pipe é só o do último lado; quem diz
    se cada trilha chegou ao fim é o arquivo que ela deixa.

    As marcas saem antes: o worker que reinicia refaz o job interrompido nesta mesma
    pasta, e as da vez anterior parariam as trilhas ou dariam por pronta uma que falhou.
    """
    limpeza = f'del /q "{prontas[0].parent / _MARCAS_DAS_TRILHAS}" 2>nul'
    trilhas = " | ".join(f".\\{_NOME_DA_TRILHA.format(n)}" for n in range(len(prontas)))
    conferencias = [f'if not exist "{pronta}" exit /b 1' for pronta in prontas]
    return "\n".join([*_BAT_HEADER, f"{limpeza} & {trilhas}", *conferencias, concat, _BAT_FOOTER])


# ─────────────────────────────────────────────────────────────────────────────
# API pública: builder do pipeline
# ─────────────────────────────────────────────────────────────────────────────


def build_bruto_pipeline(
    video_path: Path,
    out_path: Path,
    work_dir: Path,
    tmp_dir: Path,
    segmentos: list[tuple[float, float]],
    remendo: RemendoDaWebcam | None = None,
    trilhas: int = 1,
) -> BrutoPipeline:
    """Constrói os artefatos pra gerar o bruto a partir dos segmentos.

    Args:
        video_path: vídeo de origem (.mkv ou .mp4).
        out_path: arquivo final do bruto (recomendado: nome único por geração).
        work_dir: pasta onde escrever o .bat e a concat list.
        tmp_dir: pasta onde escrever os parts intermediários (.mkv).
        segmentos: lista de (start_seg, end_seg) em coordenadas absolutas do
            vídeo de origem.  Não pode estar vazia.
        remendo: a correção da webcam atrasada, quando a live tem (D-1330).
        trilhas: quantos trechos cortar ao mesmo tempo. Com 1, um atrás do outro.

    Returns:
        BrutoPipeline com os arquivos a escrever (`files`), o comando a
        executar (`cmd`) e o `tmp_dir` usado.

    Raises:
        ValueError: se ``segmentos`` estiver vazio.

    Exemplo:
        >>> p = build_bruto_pipeline(
        ...     Path("video.mkv"), Path("out.mkv"),
        ...     Path("/work"), Path("/tmp/parts"),
        ...     [(100.0, 110.0), (200.0, 215.5)],
        ... )
        >>> p.cmd[0:2]
        ['cmd', '/c']
    """
    if not segmentos:
        raise ValueError("Pelo menos um segmento é obrigatório.")

    parts = [(tmp_dir / f"part_{i:03d}.mkv").resolve() for i in range(len(segmentos))]
    concat_list = work_dir / "concat_list.txt"
    script_path = work_dir / "job_bruto.bat"

    cortes: list[str] = [
        _cmd_da_part(video_path, segmento, part, remendo, i)
        for i, (segmento, part) in enumerate(zip(segmentos, parts, strict=True))
    ]
    # D-1300: o concat escreve na temporária e só o `move` (renomeio, mesmo volume)
    # entrega. Morto no meio, não sobra um `clip_raw` pela metade com cara de pronto.
    montado = (tmp_dir / "bruto_montado.mkv").resolve()
    concat = _concat_cmd_losslesscut_style(concat_list, montado)
    entrega = f'{concat} && move /y "{montado}" "{out_path}" >nul'

    concat_content = "\n".join(f"file '{str(p).replace(chr(92), '/')}'" for p in parts)

    files = {concat_list: concat_content}
    divisao = _dividir_em_trilhas(segmentos, trilhas)
    if len(divisao) > 1:
        prontas = [(tmp_dir / f"trilha_{n}.pronta").resolve() for n in range(len(divisao))]
        falhou = (tmp_dir / "trilha.falhou").resolve()
        for n, indices in enumerate(divisao):
            da_trilha = [cortes[i] for i in indices]
            files[work_dir / _NOME_DA_TRILHA.format(n)] = _bat_da_trilha(
                da_trilha, prontas[n], falhou
            )
        files[script_path] = _bat_com_trilhas(prontas, entrega)
    else:
        files[script_path] = _bat_for([*cortes, entrega])

    return BrutoPipeline(
        files=files,
        cmd=["cmd", "/c", script_path.name],
        tmp_dir=tmp_dir,
    )
