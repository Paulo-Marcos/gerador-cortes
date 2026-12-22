"""O vigia de silêncio do download é UM só, não um por linha (D-1333).

O vigia da D-753 cancelava o `threading.Timer` e criava outro a cada linha do
yt-dlp: 20 000 threads no teste da saída gigante (D-653) e uma por linha de
progresso num download real. Com a máquina cheia, um desses `start()` ficou
esperando a thread nova acordar até o pytest-timeout de 5 min, e o ship da
D-1322 foi recusado duas vezes. O prazo de silêncio em si segue coberto pelos
testes da D-753.
"""

import sys
import threading

from app.core.process_runner import VigiaDeSilencio
from app.services.ingestao import _rodar_ytdlp_lendo_saida


def _falante(linhas: int) -> list[str]:
    """Um yt-dlp de mentira que escreve `linhas` linhas de progresso e sai."""
    script = f"for i in range({linhas}):\n    print('[download]  %.1f%% of 1.00GiB' % (i / 100))\n"
    return [sys.executable, "-c", script]


def _threads_iniciadas_ao_rodar(monkeypatch, linhas: int) -> list[threading.Thread]:
    """As threads que a própria chamada iniciou; as de outras threads não contam."""
    chamadora = threading.current_thread()
    iniciadas: list[threading.Thread] = []
    original = threading.Thread.start

    def contar(thread: threading.Thread) -> None:
        if threading.current_thread() is chamadora:
            iniciadas.append(thread)
        original(thread)

    monkeypatch.setattr(threading.Thread, "start", contar)
    try:
        codigo = _rodar_ytdlp_lendo_saida(_falante(linhas), lambda _p: None)
    finally:
        monkeypatch.undo()
    assert codigo == 0
    return iniciadas


def test_o_numero_de_threads_nao_cresce_com_o_numero_de_linhas(monkeypatch):
    poucas = _threads_iniciadas_ao_rodar(monkeypatch, 1)
    muitas = _threads_iniciadas_ao_rodar(monkeypatch, 2000)

    assert len(poucas) == len(muitas) == 1, (
        f"{len(poucas)} thread(s) para 1 linha e {len(muitas)} para 2000: "
        "o vigia tem de ser um só, do começo ao fim do download"
    )


def test_o_vigia_acaba_junto_com_o_download(monkeypatch):
    """Sem o `parar` no fim, o vigia ficaria vivo os 10 minutos do prazo."""
    iniciadas = _threads_iniciadas_ao_rodar(monkeypatch, 10)

    for thread in iniciadas:
        thread.join(timeout=5)

    assert not [t for t in iniciadas if t.is_alive()], "o vigia sobreviveu ao download"


def test_sem_sinal_o_vigia_estoura_uma_vez():
    disparos = threading.Semaphore(0)
    vigia = VigiaDeSilencio(0.1, disparos.release)

    assert disparos.acquire(timeout=30), "o vigia não disparou"
    assert vigia.estourou
    assert not disparos.acquire(timeout=0.3), "disparou mais de uma vez"


def test_parado_antes_do_prazo_o_vigia_nao_estoura():
    disparos: list[bool] = []
    vigia = VigiaDeSilencio(0.5, lambda: disparos.append(True))

    vigia.parar()
    threading.Event().wait(1.0)

    assert not disparos and not vigia.estourou
