"""RN-70: o mesmo pedaço do vídeo nunca aparece como queda e como trecho que segura."""

from __future__ import annotations

import random
from datetime import date

from app.domain.publicacao.curva_de_retencao import CurvaDoVideo, marcar
from app.domain.publicacao.frente_ao_canal import TipoDeVideo, VideoMedido


def _marcar(perdas, *, ritmo, views=5000):
    pontos, atual = [0.95], 0.95
    for i in range(1, 100):
        atual = max(0.0, atual - perdas.get(i, ritmo))
        pontos.append(atual)
    video = VideoMedido(TipoDeVideo.CORTE, 1000.0, date(2026, 10, 1), views, 40.0)
    return marcar(CurvaDoVideo(video, tuple(pontos)))


def _sobrepostas(marcas):
    return [
        (q, s)
        for q in marcas.quedas
        for s in marcas.seguram
        if s.inicio_seg < q.fim_seg and q.inicio_seg < s.fim_seg
    ]


def test_o_trecho_que_segura_termina_onde_a_queda_comeca():
    """Quase parado até 8:00, uma queda, e quase parado de novo."""
    marcas = _marcar({**dict.fromkeys(range(1, 95), 0.0005), 48: 0.08}, ritmo=0.02)
    (queda,) = marcas.quedas
    antes, depois = marcas.seguram
    assert antes.fim_seg == queda.inicio_seg
    assert depois.inicio_seg == queda.fim_seg


def test_em_curva_nenhuma_as_duas_listas_se_sobrepoem():
    sorteio = random.Random(11)
    com_as_duas = 0
    for _ in range(3000):
        perdas = {i: sorteio.choice([-0.01, 0, 0, 0.001, 0.003, 0.04]) for i in range(1, 100)}
        for inicio in sorteio.sample(range(5, 85), 3):
            perdas |= dict.fromkeys(range(inicio, inicio + 12), 0.0)
        marcas = _marcar(perdas, ritmo=0, views=20_000)
        com_as_duas += bool(marcas.quedas and marcas.seguram)
        assert _sobrepostas(marcas) == []
    assert com_as_duas > 1000
