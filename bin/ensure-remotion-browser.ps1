<#
.SYNOPSIS
    Garante que o Chrome Headless Shell do Remotion esteja instalado e funcional.

.DESCRIPTION
    Porta de entrada do dev.ps1. Quem decide o caminho, baixa e confere e o
    garantir-chrome-do-remotion.cjs, que pergunta ao proprio Remotion.
    Rode APOS o `npm ci` do video-renderer; repetir nao baixa de novo.

.EXAMPLE
    powershell -File bin/ensure-remotion-browser.ps1
#>

& node (Join-Path $PSScriptRoot 'garantir-chrome-do-remotion.cjs')
exit $LASTEXITCODE
