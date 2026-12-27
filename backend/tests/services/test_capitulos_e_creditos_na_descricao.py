"""No vídeo montado, capítulos (RN-77) e créditos das lives (RN-71) dividem a descrição.

A bancada é a dos capítulos do roteiro: o corte começa em 1000 s do vídeo montado, e a
primeira passagem, `v0`, fica fora dele.
"""

import pytest
from app.domain.passagem.montagem import ItemDaMontagem
from app.domain.passagem.video_montado import VideoMontado
from app.models import Corte, Projeto
from app.services import capitulos_do_roteiro, creditos_da_descricao
from app.services.capitulos_do_corte import LIMITE_DA_DESCRICAO
from app.services.metadados import MetadadosService

from tests.services.test_capitulos_do_roteiro import _DO_ROTEIRO
from tests.services.test_capitulos_seguem_o_video import _descricao, _linhas, bancada, corte

__all__ = ["bancada", "corte"]

_PASSAGENS = [(1000, "Antes?"), (40, "O que é?"), (5, ""), (25, "Por quê?"), (30, "E daí?")]


def _live(n: int) -> str:
    return f"{n:011d}"


@pytest.fixture
def montar(corte, monkeypatch):  # noqa: F811
    monkeypatch.setattr(capitulos_do_roteiro, "AsyncSessionLocal", corte.sessoes)
    monkeypatch.setattr(creditos_da_descricao, "CREDITOS_TEMPLATE", "Apoie: {link_live}")

    async def _montar(passagens, fim_seg=1100.0):
        itens = [
            ItemDaMontagem(f"p{n}", _live(n), f"Live {n}", "", "", 100.0, 100.0 + dura, "", texto)
            for n, (dura, texto) in enumerate(passagens)
        ]
        async with corte.sessoes() as db:
            projeto = await db.get_one(Projeto, "p1")
            projeto.montagem = VideoMontado("t1", "Tema", itens).para_json()
            projeto.duracao_segundos = fim_seg
            (await db.get_one(Corte, "c1")).fim_seg = fim_seg
            await db.commit()

    corte.montar = _montar
    return corte


async def _gerar(sinopse: str) -> None:
    resultado = {"sinopse": sinopse, "hashtags": ["filosofia"]}
    await MetadadosService.substituir_resultado_meta("c1", resultado)


@pytest.mark.asyncio
async def test_os_capitulos_vem_antes_dos_creditos_e_os_dois_inteiros(montar):
    await montar.montar(_PASSAGENS)
    await _gerar("O corpo.")
    corpo, capitulos, creditos, hashtags = (await _descricao(montar)).split("\n\n")
    assert (corpo, hashtags) == ("O corpo.", "#filosofia")
    assert capitulos.splitlines() == ["Capítulos:", *_DO_ROTEIRO]
    # Só as lives das passagens que estão no corte, na ordem em que tocam.
    links = [linha.split("v=")[1][:11] for linha in creditos.splitlines() if "v=" in linha]
    assert links == [_live(n) for n in (1, 2, 3, 4)]


@pytest.mark.asyncio
async def test_perto_do_limite_quem_cede_e_o_credito_e_nao_o_capitulo(montar):
    await montar.montar(_PASSAGENS)
    await _gerar("é" * 2380)
    texto = await _descricao(montar)
    assert len(texto.encode()) <= LIMITE_DA_DESCRICAO
    assert _linhas(texto) == _DO_ROTEIRO
    assert texto.endswith("#filosofia")
    creditadas = [n for n in range(1, 5) if _live(n) in texto]
    assert creditadas in ([1], [1, 2], [1, 2, 3])


@pytest.mark.asyncio
async def test_devolver_um_trecho_nao_estoura_o_limite(montar):
    """Passada uma hora, "59:50" vira "01:09:50": três bytes a mais em cada capítulo.

    A descrição já estava cheia de créditos quando o operador devolveu o trecho removido.
    """
    await montar.montar(
        [(1000, ""), (3590, "Início?"), *((20, f"Pergunta {n}?") for n in range(20))], 4990.0
    )
    # Vários tamanhos: a folga que sobra depois do último crédito que coube muda com o texto.
    for tamanho in range(3600, 3660, 15):
        await montar.remover_trecho((1010, 1610))
        await montar.gerar_bruto()
        await _gerar("a" * tamanho)
        antes = await _descricao(montar)
        assert not any(linha.startswith("01:") for linha in _linhas(antes))
        await montar.remover_trecho()
        await montar.gerar_bruto()
        depois = await _descricao(montar)
        assert len(depois.encode()) > len(antes.encode()) + 50
        assert len(depois.encode()) <= LIMITE_DA_DESCRICAO, tamanho
