"""RN-69: o roteiro da montagem vira um projeto novo, com o vídeo pronto e um corte dentro.

Banco em arquivo e ffmpeg de verdade; só o faster-whisper e a medida da boca são dublês.
"""

# O parâmetro que pede a fixture tem o nome dela.
# ruff: noqa: F401, F811

from __future__ import annotations

import asyncio
import json
import re
import shutil
from pathlib import Path

import pytest
import pytest_asyncio
from app.domain.corte.youtube_layout import resolver_layout_em_cascata
from app.domain.projeto.sincronia_da_live import converter_caixa_em_pixels
from app.infrastructure import emenda_das_passagens
from app.infrastructure.ffmpeg_runner import probe_duracao
from app.models import Corte, MetadadoCorte, Montagem, PassagemGuardada, Projeto, StatusProjeto
from app.routers import claude_ia as rota_claude
from app.routers import montagens as rota_montagens
from app.routers import reinicio_da_live as rota_reinicio
from app.routers import temas as rota_temas
from app.services import materia_da_montagem, sincronia_da_live, video_da_montagem
from app.services.export import _intervalo_dentro_do_video, _segmentos_do_bruto
from app.services.metadados import MetadadosService
from app.services.sincronia_do_bruto import preparar_remendo_da_webcam
from app.services.tasks import esperar_as_tarefas
from sqlalchemy import select

from tests.infrastructure.test_sincronia_por_parte_no_bruto_rn64 import _gerar as _gerar_bruto
from tests.routers.test_limpar_preserva_as_passagens import (
    _DURACAO,
    _VIDEO,
    _cor_no_instante,
    _limpar,
    _passagem,
    _semear,
    api,
    live_pronta,
    raiz,
    sessoes,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="precisa do ffmpeg"),
]

_OUTRO = "zyxwvutsrqp"
# A do layout padrão, numa live de 64x64: medida com outra, ela seria medida de novo.
_CAIXA = converter_caixa_em_pixels(
    resolver_layout_em_cascata(None, "{}", "{}")["compartilhada"]["crop_facecam"], 64, 64
)


def _fala(inicio: int, fim: int) -> str:
    """Uma palavra por segundo, com o instante no nome. Densa o bastante para a RN-47."""
    return json.dumps(
        [
            {
                "start": float(s),
                "end": s + 1.0,
                "texto": f"palavra{s:02d}",
                "palavras": [{"texto": f"palavra{s:02d}", "inicio_seg": float(s)}],
            }
            for s in range(inicio, fim)
        ]
    )


def _medida(atraso_ms: int) -> str:
    degrau = {"inicio_seg": 0.0, "fim_seg": 60.0, "atraso_ms": atraso_ms}
    webcam = {"caixa": list(_CAIXA), "conclusiva": True, "degraus": [degrau]}
    return json.dumps({"versao": sincronia_da_live.VERSAO, "camadas": {"webcam": webcam}})


@pytest.fixture(autouse=True)
def _tela_pequena(monkeypatch):
    monkeypatch.setattr(emenda_das_passagens, "LARGURA", 64)
    monkeypatch.setattr(emenda_das_passagens, "ALTURA", 64)


@pytest_asyncio.fixture
async def cliente(api, sessoes, raiz, live_pronta):
    """Duas lives no app, cada uma com o seu atraso de webcam, e um roteiro com as duas."""
    app = api._transport.app
    app.include_router(rota_reinicio.router, prefix="/api/projetos")
    app.include_router(rota_montagens.router, prefix="/api/montagens")
    app.include_router(rota_claude.router, prefix="/api/claude")
    (raiz / "p2").mkdir()
    (raiz / "p2" / "video.mkv").write_bytes(live_pronta)
    async with sessoes() as db, db.begin():
        p1 = await db.get_one(Projeto, "p1")
        p1.titulo_live, p1.transcricao_raw = "Platão ao vivo", _fala(0, 60)
        p1.sincronia_da_live = _medida(700)
        db.add(
            Projeto(
                id="p2",
                youtube_url=f"https://youtu.be/{_OUTRO}",
                duracao_segundos=_DURACAO,
                arquivo_video_path="video.mkv",
                transcricao_raw=_fala(0, 60),
                sincronia_da_live=_medida(-300),
            )
        )
    await _semear(sessoes, _passagem("a", 30.0, 34.0), _passagem("b", 5.5, 9.5, video=_OUTRO))
    await _roteiro(api, "a", "b")
    return api


async def _roteiro(cliente, *ids: str) -> None:
    corpo = {"itens": [{"passagem_id": i} for i in ids]}
    assert (await cliente.put("/api/montagens/t1", json=corpo)).status_code == 200


async def _pedir(cliente):
    return await cliente.post("/api/montagens/t1/gerar")


async def _gerar(cliente) -> str:
    resposta = await _pedir(cliente)
    assert resposta.status_code == 200, resposta.text
    projeto_id = resposta.json()["projeto_id"]
    await esperar_as_tarefas(f"montagem-{projeto_id[:8]}")
    return projeto_id


async def _projeto(sessoes, projeto_id: str) -> Projeto:
    async with sessoes() as db:
        return await db.get_one(Projeto, projeto_id)


async def _projetos(sessoes) -> list[str]:
    async with sessoes() as db:
        return list(await db.scalars(select(Projeto.id)))


async def _cortes(sessoes, projeto_id: str) -> list[Corte]:
    async with sessoes() as db:
        return list(await db.scalars(select(Corte).where(Corte.projeto_id == projeto_id)))


@pytest.mark.asyncio
async def test_vira_um_projeto_com_o_video_e_um_corte_aprovado(cliente, sessoes, raiz):
    projeto_id = await _gerar(cliente)

    projeto = await _projeto(sessoes, projeto_id)
    assert (projeto.status, projeto.erro_msg) == (StatusProjeto.PRONTO, "")
    assert (projeto.titulo_live, projeto.youtube_url) == ("Platão", "")
    assert projeto.duracao_segundos == 8
    video = raiz / projeto_id / "video.mkv"
    # O brilho diz o instante da live: primeiro a passagem "a", depois a "b".
    for no_video, na_live in ((2.0, 32.0), (6.0, 7.5)):
        da_live = _cor_no_instante(raiz / "p1" / "video.mkv", na_live)[0]
        assert _cor_no_instante(video, no_video)[0] == pytest.approx(da_live, abs=1)

    (corte,) = await _cortes(sessoes, projeto_id)
    assert (corte.status, corte.titulo_proposto, corte.numero) == ("aprovado", "Platão", 1)
    assert (corte.inicio_seg, corte.fim_seg, corte.fim_hms) == (0.0, 8.0, "00:00:08.000")
    # A legenda saiu das lives, no tempo do vídeo: 30 s da live é o zero, 6 s é 4,5 s.
    falas = json.loads(projeto.transcricao_raw)
    assert [(f["start"], f["texto"]) for f in falas] == [
        *((float(i), f"palavra{30 + i}") for i in range(4)),
        *((4.5 + i, f"palavra{6 + i:02d}") for i in range(4)),
    ]
    assert corte.transcricao_final_texto.split()[0] == "palavra30"


@pytest.mark.asyncio
async def test_as_lives_de_origem_nao_mudam(cliente, sessoes, raiz):
    colunas = [c.key for c in Projeto.__table__.columns]

    async def _retrato():
        projetos = [await _projeto(sessoes, p) for p in ("p1", "p2")]
        arquivos = {a: a.stat().st_mtime_ns for p in ("p1", "p2") for a in (raiz / p).rglob("*")}
        return [[getattr(p, c) for c in colunas] for p in projetos], arquivos

    async with sessoes() as db, db.begin():
        # Nunca medida: medir para montar não pode escrever na live.
        (await db.get_one(Projeto, "p2")).sincronia_da_live = None
    antes = await _retrato()
    await _gerar(cliente)
    assert await _retrato() == antes


@pytest.mark.asyncio
async def test_varios_cliques_e_o_mesmo_roteiro_dao_um_projeto_so(cliente, sessoes):
    respostas = await asyncio.gather(*(_pedir(cliente) for _ in range(4)))
    (projeto_id,) = {r.json()["projeto_id"] for r in respostas}
    assert sorted(r.json()["ja_existia"] for r in respostas) == [False, True, True, True]
    await esperar_as_tarefas(f"montagem-{projeto_id[:8]}")

    # Pronto, ele é o mesmo; mexer só numa pergunta não muda o vídeo.
    corpo = {"itens": [{"passagem_id": "a", "pergunta": "Por quê?"}, {"passagem_id": "b"}]}
    await cliente.put("/api/montagens/t1", json=corpo)
    assert (await _pedir(cliente)).json() == {"projeto_id": projeto_id, "ja_existia": True}
    assert len(await _projetos(sessoes)) == 3

    # Outra ordem é outro vídeo, e o primeiro fica: pode já ter sido editado ou publicado.
    await _roteiro(cliente, "b", "a")
    outro = await _gerar(cliente)
    assert outro != projeto_id
    assert (await _projeto(sessoes, projeto_id)).status == StatusProjeto.PRONTO


@pytest.mark.asyncio
async def test_sem_o_video_de_uma_passagem_nao_gera_e_diz_qual(cliente, sessoes, raiz):
    (raiz / "p1" / "video.mkv").unlink()
    resposta = await _pedir(cliente)
    assert resposta.status_code == 400
    assert "00:00:30 → 00:00:34" in resposta.json()["detail"]
    assert "00:00:05" not in resposta.json()["detail"]
    assert await _projetos(sessoes) == ["p1", "p2"]


@pytest.mark.asyncio
async def test_a_copia_estragada_no_disco_conta_como_ausente(cliente, sessoes, raiz):
    await _limpar(cliente)
    (copia,) = (raiz / "_passagens").glob("*")
    copia.write_bytes(copia.read_bytes()[: copia.stat().st_size // 2])
    assert (await _pedir(cliente)).status_code == 400
    assert await _projetos(sessoes) == ["p1", "p2"]


@pytest.mark.asyncio
async def test_roteiro_vazio_ou_tema_que_nao_existe(cliente):
    assert (await cliente.post("/api/montagens/t2/gerar")).status_code == 400
    assert (await cliente.post("/api/montagens/nada/gerar")).status_code == 404


def _imagens_pedidas(monkeypatch) -> list[emenda_das_passagens.Pedaco]:
    pedidos: list[emenda_das_passagens.Pedaco] = []
    original = emenda_das_passagens.emendar

    async def _espiar(pedacos, *resto):
        pedidos.extend(pedacos)
        await original(pedacos, *resto)

    monkeypatch.setattr(emenda_das_passagens, "emendar", _espiar)
    return pedidos


@pytest.mark.asyncio
async def test_cada_passagem_leva_o_atraso_da_sua_live(cliente, sessoes, monkeypatch):
    pedidos = _imagens_pedidas(monkeypatch)
    projeto = await _projeto(sessoes, await _gerar(cliente))
    assert [
        [(i.inicio_seg, i.fim_seg, i.atraso_ms, i.caixa_px) for i in p.imagens] for p in pedidos
    ] == [[(30.0, 34.0, 700, _CAIXA)], [(5.5, 9.5, -300, _CAIXA)]]
    assert json.loads(projeto.montagem)["sem_correcao"] == []


@pytest.mark.asyncio
async def test_o_video_montado_nunca_e_corrigido_de_novo(cliente, sessoes, raiz, monkeypatch):
    """Ele já sai com a webcam no lugar: medir e corrigir o conjunto estragaria os dois."""
    projeto_id = await _gerar(cliente)

    async def _nao_pode(*_):
        raise AssertionError("mediu o vídeo montado")

    monkeypatch.setattr(sincronia_da_live, "_medir", _nao_pode)
    medida = await sincronia_da_live.obter_medida_em_dia(
        projeto_id, raiz / projeto_id / "video.mkv", ao_medir=lambda: None
    )
    assert medida is None
    assert await sincronia_da_live.medir_sincronia_da_live(projeto_id, refazer=True) is None


@pytest.mark.asyncio
async def test_o_bruto_do_video_montado_sai_inteiro_pelo_caminho_de_sempre(
    cliente, sessoes, raiz, tmp_path_factory
):
    projeto = await _projeto(sessoes, await _gerar(cliente))
    (corte,) = await _cortes(sessoes, projeto.id)
    video = raiz / projeto.id / "video.mkv"
    trechos = _segmentos_do_bruto(corte, *_intervalo_dentro_do_video(corte, projeto), [])
    remendo = await preparar_remendo_da_webcam(corte, projeto, video, trechos)
    assert (trechos, remendo) == ([(0.0, 8.0)], None)

    bruto = _gerar_bruto(video, tmp_path_factory.mktemp("bruto"), trechos, remendo)

    assert await probe_duracao(bruto) == pytest.approx(8.0, abs=0.1)
    for instante in (1.0, 6.0):
        do_video = _cor_no_instante(video, instante)[0]
        assert _cor_no_instante(bruto, instante)[0] == pytest.approx(do_video, abs=2)


@pytest.mark.asyncio
async def test_a_live_removida_deixa_a_medida_com_a_passagem(cliente, sessoes, monkeypatch):
    """Na passagem do tema e na cópia da montagem: qualquer uma pode ser a que sobra."""
    assert (await cliente.delete("/api/projetos/p1")).status_code == 200
    async with sessoes() as db, db.begin():
        assert '"atraso_ms": 700' in (await db.get_one(PassagemGuardada, "a")).sincronia
        assert (await db.get_one(PassagemGuardada, "b")).sincronia is None
    pedidos = _imagens_pedidas(monkeypatch)
    transcrita = _dublar_o_whisper(monkeypatch)

    projeto = await _projeto(sessoes, await _gerar(cliente))

    assert [i.atraso_ms for i in pedidos[0].imagens] == [700]
    assert json.loads(projeto.montagem)["sem_correcao"] == []
    # Sem a legenda de uma das lives, o vídeo inteiro é transcrito aqui (RN-49).
    assert transcrita == [str(Path(projeto.id) / "video.mkv")]
    assert "do computador" in projeto.transcricao_raw


@pytest.mark.asyncio
async def test_sem_medida_e_sem_live_sai_como_estava_e_fica_registrado(
    cliente, sessoes, monkeypatch
):
    async with sessoes() as db, db.begin():
        (await db.get_one(Projeto, "p1")).sincronia_da_live = None
    await cliente.delete("/api/projetos/p1")
    pedidos = _imagens_pedidas(monkeypatch)
    _dublar_o_whisper(monkeypatch)
    projeto = await _projeto(sessoes, await _gerar(cliente))
    assert pedidos[0].imagens == ()
    assert json.loads(projeto.montagem)["sem_correcao"] == ["a"]


def _dublar_o_whisper(monkeypatch) -> list[str]:
    pedidos: list[str] = []

    async def _transcrever(video_path, _motivo, _canal):
        pedidos.append(str(Path(*Path(video_path).parts[-2:])))
        return [{"start": 0.0, "end": 8.0, "texto": "fala do computador " * 5}]

    monkeypatch.setattr(materia_da_montagem, "transcrever_no_lugar_da_legenda", _transcrever)
    return pedidos


@pytest.mark.asyncio
async def test_a_falha_vira_erro_com_motivo_e_nao_solta_as_passagens(
    cliente, sessoes, raiz, monkeypatch
):
    monkeypatch.setattr(emenda_das_passagens, "_livre_no_disco", lambda _p: 5_000_000)
    projeto_id = await _gerar(cliente)
    projeto = await _projeto(sessoes, projeto_id)
    assert projeto.status == StatusProjeto.ERRO
    assert "Falta espaço em disco" in projeto.erro_msg
    assert await _cortes(sessoes, projeto_id) == []

    # Enquanto o vídeo não sai, a passagem não some do disco nem fora do tema e do roteiro.
    await _limpar(cliente)
    await _roteiro(cliente, "b")
    assert (await cliente.delete("/api/temas/passagens/a")).status_code == 204
    assert len(list((raiz / "_passagens").glob(f"{_VIDEO}*"))) == 1
    # Removido o projeto que a segurava, a cópia não é de mais ninguém.
    assert (await cliente.delete(f"/api/projetos/{projeto_id}")).status_code == 200
    assert not list((raiz / "_passagens").glob(f"{_VIDEO}*"))


@pytest.mark.asyncio
async def test_pronto_o_video_solta_a_copia_que_so_ele_usava(cliente, raiz, monkeypatch):
    with monkeypatch.context() as sem_disco:
        sem_disco.setattr(emenda_das_passagens, "_livre_no_disco", lambda _p: 5_000_000)
        projeto_id = await _gerar(cliente)
    await _roteiro(cliente, "b")
    await cliente.delete("/api/temas/passagens/a")
    # Nem o tema nem o roteiro a têm mais: a cópia e a medida ficam pelo vídeo em erro.
    await cliente.delete("/api/projetos/p1")
    pedidos = _imagens_pedidas(monkeypatch)
    _dublar_o_whisper(monkeypatch)
    await cliente.post(f"/api/projetos/{projeto_id}/reiniciar")
    await esperar_as_tarefas(f"montagem-{projeto_id[:8]}")
    assert [i.atraso_ms for i in pedidos[0].imagens] == [700]
    assert (raiz / projeto_id / "video.mkv").is_file()
    assert not list((raiz / "_passagens").glob(f"{_VIDEO}*"))


@pytest.mark.asyncio
async def test_reiniciar_monta_de_novo_e_nao_duplica_o_corte(cliente, sessoes, monkeypatch):
    with monkeypatch.context() as sem_disco:
        sem_disco.setattr(emenda_das_passagens, "_livre_no_disco", lambda _p: 5_000_000)
        projeto_id = await _gerar(cliente)

    for _ in range(2):
        resposta = await cliente.post(f"/api/projetos/{projeto_id}/reiniciar")
        assert (resposta.status_code, resposta.json()["etapa"]) == (200, "montar")
        await esperar_as_tarefas(f"montagem-{projeto_id[:8]}")
        assert (await _projeto(sessoes, projeto_id)).status == StatusProjeto.PRONTO
        assert len(await _cortes(sessoes, projeto_id)) == 1
        async with sessoes() as db, db.begin():
            (await db.get_one(Projeto, projeto_id)).status = StatusProjeto.ERRO


@pytest.mark.asyncio
async def test_o_video_limpo_do_disco_se_monta_de_novo_no_mesmo_projeto(cliente, sessoes, raiz):
    projeto_id = await _gerar(cliente)
    async with sessoes() as db, db.begin():
        (await db.get_one(Projeto, projeto_id)).transcricao_raw = _fala(0, 8)
    video = raiz / projeto_id / "video.mkv"
    video.unlink()
    assert (await _pedir(cliente)).json() == {"projeto_id": projeto_id, "ja_existia": True}
    await esperar_as_tarefas(f"montagem-{projeto_id[:8]}")
    assert video.is_file()
    # A fala que o operador corrigiu fica.
    assert (await _projeto(sessoes, projeto_id)).transcricao_raw == _fala(0, 8)
    assert len(await _cortes(sessoes, projeto_id)) == 1


@pytest.mark.asyncio
async def test_o_reinicio_do_app_no_meio_vira_erro_que_se_reinicia(cliente, sessoes):
    projeto_id = await _gerar(cliente)
    for status in (
        StatusProjeto.PENDENTE,
        StatusProjeto.BAIXANDO,
        StatusProjeto.TRANSCREVENDO,
    ):
        async with sessoes() as db, db.begin():
            (await db.get_one(Projeto, projeto_id)).status = status
            (await db.get_one(Projeto, "p1")).status = status
        await video_da_montagem.destravar_interrompidas()
        projeto = await _projeto(sessoes, projeto_id)
        assert projeto.status == StatusProjeto.ERRO
        assert "Reiniciar" in projeto.erro_msg
        # A live do YouTube tem os seus próprios caminhos.
        assert (await _projeto(sessoes, "p1")).status == status


@pytest.mark.asyncio
async def test_cancelar_pela_fila_nao_deixa_a_montagem_presa(cliente, sessoes, monkeypatch):
    comecou = asyncio.Event()

    async def _sem_fim(*_):
        comecou.set()
        await asyncio.sleep(60)

    monkeypatch.setattr(emenda_das_passagens, "emendar", _sem_fim)
    projeto_id = (await _pedir(cliente)).json()["projeto_id"]
    await asyncio.wait_for(comecou.wait(), 10)
    (tarefa,) = [t for t in asyncio.all_tasks() if t.get_name() == f"montagem-{projeto_id[:8]}"]
    tarefa.cancel()
    await asyncio.wait([tarefa])
    projeto = await _projeto(sessoes, projeto_id)
    assert (projeto.status, "interrompida" in projeto.erro_msg) == (StatusProjeto.ERRO, True)


@pytest.mark.asyncio
@pytest.mark.parametrize("quando", ["medir_a_webcam", "obter_legenda"])
async def test_remover_o_projeto_no_meio_nao_deixa_video_sem_dono(
    cliente, sessoes, raiz, monkeypatch, quando
):
    original = getattr(materia_da_montagem, quando)

    async def _remover_antes(*args):
        (novo,) = set(await _projetos(sessoes)) - {"p1", "p2"}
        assert (await cliente.delete(f"/api/projetos/{novo}")).status_code == 200
        return await original(*args)

    monkeypatch.setattr(materia_da_montagem, quando, _remover_antes)
    _dublar_o_whisper(monkeypatch)
    projeto_id = await _gerar(cliente)
    assert await _projetos(sessoes) == ["p1", "p2"]
    assert not (raiz / projeto_id).exists()


@pytest.mark.asyncio
async def test_remover_durante_a_emenda_apaga_o_que_ela_gravou(cliente, sessoes, raiz, monkeypatch):
    original = emenda_das_passagens.emendar
    gravou = []

    async def _emendar(pedacos, destino, avancar):
        (novo,) = set(await _projetos(sessoes)) - {"p1", "p2"}
        assert (await cliente.delete(f"/api/projetos/{novo}")).status_code == 200
        await original(pedacos, destino, avancar)
        gravou.append(destino.is_file())

    monkeypatch.setattr(emenda_das_passagens, "emendar", _emendar)
    projeto_id = await _gerar(cliente)
    assert gravou == [True]
    assert not (raiz / projeto_id).exists()


@pytest.mark.asyncio
async def test_removido_durante_a_medida_nem_comeca_a_emendar(cliente, sessoes, monkeypatch):
    pedidos = _imagens_pedidas(monkeypatch)

    async def _remover(itens, _lives):
        (novo,) = set(await _projetos(sessoes)) - {"p1", "p2"}
        await cliente.delete(f"/api/projetos/{novo}")
        return [None] * len(itens)

    monkeypatch.setattr(materia_da_montagem, "medir_a_webcam", _remover)
    await _gerar(cliente)
    assert pedidos == []


@pytest.mark.asyncio
async def test_recomecar_o_que_ja_esta_montando_nao_monta_duas_vezes(cliente, monkeypatch):
    pedidos = _imagens_pedidas(monkeypatch)
    projeto_id = (await _pedir(cliente)).json()["projeto_id"]
    await video_da_montagem.recomecar(projeto_id)
    await esperar_as_tarefas(f"montagem-{projeto_id[:8]}")
    assert len(pedidos) == 2  # as duas passagens, uma vez cada


@pytest.mark.asyncio
async def test_recusa_o_que_so_vale_para_live_do_youtube(cliente, sessoes):
    projeto_id = await _gerar(cliente)
    base = f"/api/projetos/{projeto_id}"
    intervalo = {"inicio_hms": "00:00:00", "fim_hms": "00:00:05"}
    pedidos = [
        cliente.post(f"{base}/reanalisar"),
        cliente.post(f"{base}/analisar-intervalo", json=intervalo),
        cliente.post(f"{base}/analise/importar", json={"cortes": [{"titulo_proposto": "x"}]}),
        cliente.get(f"{base}/analise/prompt"),
        cliente.get(f"{base}/analise-intervalo/prompt", params=intervalo),
        cliente.post(f"{base}/rebaixar-video"),
        cliente.post(f"{base}/refazer-transcricao"),
        cliente.put(f"{base}/sincronia-legenda", json={"offset_segundos": 1}),
        cliente.post(f"/api/claude/projeto/{projeto_id}/analisar"),
    ]
    for pedido in pedidos:
        resposta = await pedido
        assert (resposta.status_code, resposta.request.url.path) == (
            400,
            resposta.request.url.path,
        )
        assert "montado com passagens" in resposta.json()["detail"]
    assert len(await _cortes(sessoes, projeto_id)) == 1


@pytest.mark.asyncio
async def test_no_corte_montado_nao_se_guarda_passagem(cliente, sessoes):
    """Seria uma passagem de live nenhuma. A tela do corte abre, sem nenhuma guardada."""
    projeto_id = await _gerar(cliente)
    (corte,) = await _cortes(sessoes, projeto_id)
    rota = f"/api/temas/passagens-do-corte/{corte.id}"
    lista = await cliente.get(rota)
    assert (lista.status_code, lista.json()) == (200, {"passagens": []})
    guardar = await cliente.post(rota, json={"tema": "Ética", "inicio_seg": 0, "fim_seg": 3})
    assert guardar.status_code == 400
    assert "montado com passagens" in guardar.json()["detail"]


@pytest.mark.asyncio
async def test_a_descricao_credita_as_lives_e_nao_tem_link_quebrado(cliente, sessoes):
    """O vídeo não tem link próprio: no lugar dele vão os das lives de origem (RN-71)."""
    (corte,) = await _cortes(sessoes, await _gerar(cliente))
    await MetadadosService.importar_resultado_meta(
        corte.id, {"sinopse": "O corpo.", "hashtags": ["filosofia"]}
    )
    async with sessoes() as db:
        meta = (
            await db.scalars(select(MetadadoCorte).where(MetadadoCorte.corte_id == corte.id))
        ).one()
    texto = meta.descricao_youtube
    assert texto.startswith("O corpo.\n\n") and texto.endswith("\n\n#filosofia")
    links = re.findall(r"https://www\.youtube\.com/watch\?v=(\S+)&t=(\d+)s", texto)
    assert [inicio for _, inicio in links] == ["30", "5"] and links[1][0] == _OUTRO
    assert meta.link_live_com_timestamp == ""
