# dono-do-processo.ps1 - De quem e um processo que cita este checkout (D-1306).
# Dot-source: dev.ps1 e clean-dev.ps1, que definem a Test-CortadorProcess.
#
# O node_modules e o .venv de um worktree sao juncoes para os da arvore principal,
# e o Node resolve a juncao: o ffmpeg.exe que o Remotion lanca num render do
# worktree aparece com o caminho da PRINCIPAL, e a limpeza dela o encerrava no
# meio do render. O caminho de pasta compartilhada nao prova a posse; ali decide
# quem lancou o processo. Mesmo criterio do lancado_por_worktree do
# bin\servidores.py: mudou um, mude o outro (o teste da D-1306 compara os tres).

function Get-WorktreesDoCheckout {
    # Os outros worktrees, quando $Base e a arvore principal. Le o registro do
    # git, .git\worktrees\<nome>\gitdir. Num worktree o .git e um arquivo, e a
    # lista sai vazia: as juncoes apontam sempre para a principal.
    param([string]$Base)

    # LiteralPath: um [ no caminho do checkout viraria curinga, e a lista sairia vazia.
    foreach ($pasta in @(Get-ChildItem -LiteralPath "$Base/.git/worktrees" -Directory -ErrorAction SilentlyContinue)) {
        $registro = Join-Path $pasta.FullName "gitdir"
        $alvo = "$(Get-Content -LiteralPath $registro -Encoding UTF8 -TotalCount 1 -ErrorAction SilentlyContinue)".Trim()
        if (-not $alvo) { continue }
        # O git grava absoluto ou relativo a esta pasta (worktree.useRelativePaths).
        Split-Path -Parent ([IO.Path]::GetFullPath([IO.Path]::Combine($pasta.FullName, $alvo)))
    }
}

function Test-LancadoPorWorktree {
    # Sobe do processo aos pais vivos; decide o primeiro que se identifica. Se
    # ninguem se identifica (o orfao), vale o caminho, e ele e deste checkout.
    param($Processo, [string]$Base, [string[]]$Worktrees)

    $fronteira  = '(?=[/"''\s]|$)'
    $aninhado   = '(?!/\.claude/worktrees/)'
    $porJuncao  = '(?!/[^"''\s]*(node_modules|\.venv)' + $fronteira + ')'
    $escapar    = { param($pasta) [regex]::Escape(($pasta -replace '\\', '/').TrimEnd('/')) }
    $daqui      = (& $escapar $Base) + $aninhado + $porJuncao + $fronteira
    $deWorktree = @($Worktrees | Where-Object { $_ } | ForEach-Object { (& $escapar $_) + $aninhado + $fronteira })

    $vistos = @{}
    $atual = $Processo
    while ($atual -and -not $vistos.ContainsKey([int]$atual.ProcessId)) {
        $vistos[[int]$atual.ProcessId] = $true
        $linha = "$($atual.CommandLine)" -replace '\\', '/'
        foreach ($padrao in $deWorktree) { if ($linha -match $padrao) { return $true } }
        # ffmpeg e ffprobe so leem e gravam arquivos: citar uma midia do checkout
        # nao diz quem os lancou.
        if ($atual.Name -notmatch '^(ffmpeg|ffprobe)' -and $linha -match $daqui) { return $false }
        $pai = Get-CimInstance Win32_Process -Filter "ProcessId=$($atual.ParentProcessId)" -ErrorAction SilentlyContinue
        # O Windows reaproveita PID: "pai" nascido depois do filho e outro programa.
        if ($pai -and $pai.CreationDate -gt $atual.CreationDate) { return $false }
        $atual = $pai
    }
    return $false
}

function Test-ProcessoDoCheckout {
    # A decisao inteira: cita este checkout e nao foi lancado por um worktree.
    param($Processo, [string]$Base)

    if (-not (Test-CortadorProcess -CommandLine $Processo.CommandLine -ExecutablePath $Processo.ExecutablePath)) {
        return $false
    }
    return -not (Test-LancadoPorWorktree -Processo $Processo -Base $Base -Worktrees @(Get-WorktreesDoCheckout -Base $Base))
}
