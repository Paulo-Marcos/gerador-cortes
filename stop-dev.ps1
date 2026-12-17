# stop-dev.ps1 - Encerra os processos DESTE checkout e confere que as portas
# soltaram (D-1297).
#
# Quem decide e o bin\servidores.py, pelo mesmo criterio em qualquer pasta:
#   1. o registro .guia\servidores\ (dev.ps1, studio.ps1 e `servidores.py
#      subir` gravam ali o PID e o instante de criacao de cada servidor);
#   2. a varredura: python, node e ffmpeg com o caminho DESTE checkout na linha
#      de comando, e o powershell -File do dev.ps1/studio.ps1 daqui. Nunca por
#      nome sozinho: na mesma maquina rodam a PROD, outros worktrees e apps de
#      terceiros em node.
# Sai com 0 so quando nenhuma porta de processo deste checkout ficou escutando.
#
# Rodado na PROD, para a PROD; rodado num worktree, so aquele worktree.

$BASE = $PSScriptRoot
$VenvPython = Join-Path $BASE "backend\.venv\Scripts\python.exe"
$PythonExe = if (Test-Path $VenvPython) { $VenvPython } else { "python" }

& $PythonExe (Join-Path $BASE "bin\servidores.py") parar --varrer
exit $LASTEXITCODE
