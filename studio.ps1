# studio.ps1 - Sobe o Remotion Studio sob demanda (D-1297).
#
# Saiu do start da PROD: ocupava ~0,5 GB o dia inteiro para servir um botao,
# o "Abrir no Studio" da Pos-producao. Rode este script antes de usar o botao;
# Ctrl+C nesta janela (ou o stop-dev.ps1) encerra.
#
# A porta e a do dev.ps1: 3200, ou a do dev.ports.local.ps1 quando existe. Ela
# precisa casar com `remotion_studio_port` do backend, que monta a URL do botao.

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$BASE = $PSScriptRoot
$BackendPort  = 8000
$RemotionPort = 3200
$portsOverride = Join-Path $BASE "dev.ports.local.ps1"
if (Test-Path $portsOverride) { . $portsOverride }

$ocupada = Get-NetTCPConnection -LocalPort $RemotionPort -State Listen -ErrorAction SilentlyContinue |
    Select-Object -First 1
if ($ocupada) {
    $dono = Get-CimInstance Win32_Process -Filter "ProcessId=$($ocupada.OwningProcess)" -ErrorAction SilentlyContinue
    Write-Host "  A porta $RemotionPort ja esta em uso por $($dono.Name) (PID $($ocupada.OwningProcess))." -ForegroundColor Yellow
    Write-Host "  Se e o Studio, ele ja esta no ar: use o botao normalmente." -ForegroundColor Yellow
    exit 1
}

. (Join-Path $BASE "bin\registro-de-servidores.ps1")
$registro = Register-Servidor -Pasta (Join-Path $BASE ".guia\servidores") -ProcessId $PID `
    -Nome "remotion-studio" -Porta $RemotionPort -Comando "studio.ps1"

Write-Host ""
Write-Host "  Remotion Studio " -ForegroundColor Magenta -NoNewline
Write-Host "http://localhost:$RemotionPort  (Ctrl+C encerra)"
Write-Host ""

$env:LANG = "en_US.UTF-8"
$env:REMOTION_BACKEND_URL = "http://localhost:$BackendPort"
Push-Location (Join-Path $BASE "video-renderer")
try {
    & npm.cmd run dev -- --no-open --port $RemotionPort
} finally {
    Pop-Location
    if ($registro) { Remove-Item -LiteralPath $registro -ErrorAction SilentlyContinue }
}
