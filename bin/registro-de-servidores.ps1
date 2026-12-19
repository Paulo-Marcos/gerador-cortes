# registro-de-servidores.ps1 - Grava o PID de um servidor no registro do
# checkout (D-1297). Dot-source: dev.ps1 e studio.ps1.
#
# O formato e o do bin\servidores.py, que le e encerra estas entradas: um
# .json por PID em .guia\servidores\. O stop-dev.ps1 parte daqui para encerrar
# exatamente o que este checkout subiu.

function Register-Servidor {
    param(
        [string]$Pasta,
        [int]$ProcessId,
        [string]$Nome,
        $Porta = $null,
        [string]$Comando = ""
    )

    # O registro ajuda a parar; falhar ao grava-lo nunca impede o app de subir.
    try {
        New-Item -ItemType Directory -Force -Path $Pasta | Out-Null
        # O instante de criacao prova, na hora de parar, que o PID ainda e o
        # mesmo processo: o Windows reaproveita numero de PID.
        $inicio = (Get-Process -Id $ProcessId -ErrorAction Stop).StartTime
        $entrada = [ordered]@{
            pid     = $ProcessId
            criado  = ([DateTimeOffset]$inicio).ToUnixTimeMilliseconds() / 1000.0
            nome    = $Nome
            porta   = $Porta
            comando = $Comando
            inicio  = (Get-Date).ToString('s')
        }
        $arquivo = Join-Path $Pasta "$ProcessId.json"
        $entrada | ConvertTo-Json | Set-Content -Path $arquivo -Encoding UTF8
        return $arquivo
    } catch {
        return $null
    }
}
