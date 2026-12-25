"""O primeiro `import cv2` é feito por uma thread de cada vez.

Enquanto carrega, o cv2 sai do `sys.modules` por um instante. A medição da sincronia
começa com três threads: a que chegava nessa hora recebia o módulo pela metade
(`module 'cv2' has no attribute 'data'`) e derrubava a medição da live.
"""

import builtins
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import cv2  # noqa: F401 — já carregado: o cv2 se importa a si mesmo na carga, e sujaria a conta
from app.infrastructure import detector_rosto


def test_duas_threads_nao_importam_o_opencv_ao_mesmo_tempo(monkeypatch):
    importar = builtins.__import__
    dentro, simultaneas = [], []

    def espiar(nome, *args, **kwargs):
        if nome != "cv2":
            return importar(nome, *args, **kwargs)
        dentro.append(threading.get_ident())
        simultaneas.append(len(dentro))
        time.sleep(0.05)
        dentro.pop()
        return importar(nome, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", espiar)
    with ThreadPoolExecutor(3) as threads:
        list(threads.map(lambda _: detector_rosto._importar_cv2(), range(3)))
    assert simultaneas == [1, 1, 1]
