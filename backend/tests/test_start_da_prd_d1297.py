"""O start da PROD não sobe o Vite nem o Studio; os comandos novos ligam no lugar certo (D-1297).

Os scripts PowerShell só rodam no Windows; o comportamento de verdade está
testado no Python que eles chamam (`test_frontend_prd_d1297`,
`test_servidores_d1297`). Aqui se guarda a LIGAÇÃO: de nada vale o servidor do
build se o `dev.ps1` voltar a subir o Vite na PROD, nem o `parar` se o
`stop-dev.ps1` deixar de varrer.
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _sem_comentarios(nome: str) -> str:
    texto = (RAIZ / nome).read_text(encoding="utf-8-sig")
    return re.sub(r"^[ \t]*#.*$", "", texto, flags=re.MULTILINE)


def _bloco_do_modo_prod(texto: str) -> str:
    """O `if ($Modo -eq 'prod') {...}` que monta a lista de serviços."""
    achado = re.search(
        r"^if \(\$Modo -eq 'prod'\) \{\n(\s*\$frontend = \$services.*?)^\}\n\s*\$portaDoServico",
        texto,
        re.MULTILINE | re.DOTALL,
    )
    assert achado, "bloco do modo prod não encontrado no dev.ps1"
    return achado.group(1)


def test_modo_padrao_e_prod_sem_o_arquivo_de_portas_do_dev():
    texto = _sem_comentarios("dev.ps1")
    assert "[ValidateSet('auto', 'dev', 'prod')][string]$Modo = 'auto'" in texto
    assert re.search(
        r"\$Modo = if \(Test-Path \$portsOverride\) \{ 'dev' \} else \{ 'prod' \}", texto
    )


def test_prod_tira_o_studio_e_troca_o_vite_pelo_build():
    bloco = _bloco_do_modo_prod(_sem_comentarios("dev.ps1"))
    assert "$services = @($services | Where-Object { $_.Name -ne 'remotion' })" in bloco
    assert "frontend_prd.py" in bloco
    assert "servir --porta $FrontendPort" in bloco
    assert "npm" not in bloco


def test_prod_compila_antes_de_servir_e_depois_do_renderer():
    texto = _sem_comentarios("dev.ps1")
    # O build lê video-renderer/src: o node_modules do renderer vem antes.
    assert re.search(
        r"Confirm-RemotionReady\s*\nif \(\$Modo -eq 'prod'\) \{ Confirm-FrontendCompilado \}", texto
    )


def test_prod_nao_exige_a_porta_do_studio_livre():
    texto = _sem_comentarios("dev.ps1")
    assert re.search(
        r"if \(\$Modo -eq 'prod'\) \{\s*@\(\$BackendPort, \$FrontendPort, \$WorkerPort\)", texto
    )


def test_stop_dev_varre_pelo_servidores_py():
    texto = _sem_comentarios("stop-dev.ps1")
    assert re.search(r'bin\\servidores\.py"\) parar --varrer', texto)
    assert "exit $LASTEXITCODE" in texto
    # Nunca por nome: nada de Stop-Process/taskkill por imagem no próprio script.
    assert "Stop-Process" not in texto and "taskkill" not in texto.lower()


def test_studio_sob_demanda_registra_o_pid_e_usa_a_porta_do_backend():
    texto = _sem_comentarios("studio.ps1")
    assert "Register-Servidor" in texto
    assert "npm.cmd run dev -- --no-open --port $RemotionPort" in texto
    assert "$RemotionPort = 3200" in texto
