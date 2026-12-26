# Troubleshooting — CutCut

Problemas conhecidos de operação/instalação e onde investigar, consolidados a partir do
[SETUP.md](SETUP.md) e do [render-pipeline.md](ai-index/render-pipeline.md).

---

## Setup / Instalação

### O Chrome do Remotion não baixa ou não abre

O Remotion baixa um Chrome próprio para renderizar, na pasta `video-renderer/node_modules/.remotion`
(o `npm ci` a apaga). Se ele ficar pela metade, o render "conclui" com exit 0 mas **não gera
arquivo**. Por isso o `dev.ps1` confere, a cada subida, se ele abre. À mão, a partir da raiz:

```powershell
powershell -File bin/ensure-remotion-browser.ps1
```

O script pergunta ao Remotion onde está o navegador, baixa se faltar e, se ele não abrir, baixa de
novo uma vez. No Windows o arquivo vem de `remotion.media`: rede que bloqueia esse endereço faz o
download falhar.

---

## Render Pipeline (Remotion + Native Worker)

### Tela preta no overlay

- Verificar codec/profile dos `chunk_*.mov`.
- Verificar filter graph em `build_overlay_filter_string()`.

### Pipeline pulando etapa indevida

- Verificar `pipeline-status`.
- Verificar `_limpar_a_partir_de()` em `pipeline_render.py`.
- `_validar_video_completo()` não deve reprovar MP4 grande apenas porque `ffprobe` não retornou
  `duration`; bloquear somente arquivo pequeno ou erro claro como `moov atom not found`.

### Worker lento ou Exit 134

- Exit code `134` normalmente indica crash Node/Chromium por encoder/GPU/heap nativo.
- Antes de trocar codec, conferir se o comando preserva: ProRes 4444 + PNG + `yuva444p10le` +
  `--gl=angle` + `--log=warn` + `--concurrency 1`.
- Se travar em `Bundling 6%`, limpar caches regeneráveis: `video-renderer/build`,
  `video-renderer/node_modules/.cache`, `video-renderer/node_modules/.remotion`.
- Paralelismo de overlays: `REMOTION_OVERLAY_PARALLEL` (default 2). O Python também dispara
  overlays em batch — `_MAX_OVERLAYS_PARALLEL` em `pipeline_render.py` deve casar com esse valor.

Mais contexto de arquitetura do pipeline em [render-pipeline.md](ai-index/render-pipeline.md).
