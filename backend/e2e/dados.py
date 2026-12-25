"""O canal inventado que as telas mostram na suíte de ponta a ponta.

Cada estado que muda o desenho de uma tela tem um representante: live em cada
status, corte em cada passo da esteira, short em cada curadoria e com nenhuma,
algumas e todas as redes. Id legível (`corte-no-ar`) porque ele aparece na URL
e na mensagem de falha. Nada vem de canal de verdade.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from app.domain.passagem.montagem import ItemDaMontagem, PapelDaPassagem, itens_para_json
from app.models import (
    Corte,
    LiveCandidata,
    MetadadoCorte,
    MetadadoShort,
    Montagem,
    PassagemGuardada,
    Projeto,
    PublicacaoShort,
    Short,
    StatusCorte,
    StatusProjeto,
    StatusShort,
    Tema,
)
from sqlalchemy.ext.asyncio import AsyncSession

LIVE = "live-completa"
TITULO_DA_LIVE = "A live que tem corte em todo estado"
LIVE_VAZIA = "live-sem-cortes"
CORTE_PRONTO = "corte-pronto"
FIRE = "corte-com-bruto"
FIRE_PUBLICADO = "corte-no-ar"
TEMA = "tema-longo"

_DURACAO_DO_BRUTO = 40
_DURACAO_DA_LIVE = 3600
_AGORA = datetime(2026, 12, 1, 15, 0)
ERRO_DA_LIVE = "O YouTube recusou o download (HTTP 403). Tente de novo."
_TITULO_LONGO = (
    "Um título de corte comprido de propósito, com vírgulas, números como 1.234 e uma "
    "PalavraEnormeSemNenhumEspaçoParaQuebrarNoMeioDaLinha, para ver o que a tela faz"
)
_REDES_DO_SHORT = ("youtube_shorts", "tiktok", "instagram_reels")


def _hms(segundos: float) -> str:
    return str(timedelta(seconds=int(segundos))).zfill(8)


def _legenda(inicio: int, fim: int) -> list[dict]:
    """Uma fala a cada 4 s, para a transcrição ter o que rolar."""
    return [
        {
            "inicio": s,
            "fim": s + 4,
            "start": s,
            "end": s + 4,
            "texto": f"fala inventada número {s // 4} sobre o assunto do corte",
        }
        for s in range(inicio, fim, 4)
    ]


def _cenas() -> list[dict]:
    return [
        {"tipo": "tela_cheia", "inicio": 2, "fim": 8, "texto": "A primeira ideia"},
        {"tipo": "barra_inferior", "inicio": 12, "fim": 18, "texto": "O nome de quem fala"},
        {"tipo": "destaque_numerico", "inicio": 22, "fim": 28, "numero": "42", "contexto": "casos"},
    ]


def _lives() -> list[Projeto]:
    def live(id_: str, titulo: str, status: str, dia: int, **mais) -> Projeto:
        return Projeto(
            id=id_,
            youtube_url=f"https://www.youtube.com/watch?v={id_[-11:]:_<11}",
            titulo_live=titulo,
            canal_origem="Canal de Teste",
            duracao_segundos=_DURACAO_DA_LIVE,
            data_live=f"202611{dia:02d}220000",
            status=status,
            **mais,
        )

    legenda = json.dumps(_legenda(0, _DURACAO_DA_LIVE), ensure_ascii=False)
    baixada = {"arquivo_video_path": "video.mkv", "transcricao_raw": legenda}
    return [
        live(LIVE, TITULO_DA_LIVE, StatusProjeto.ANALISADO, 28, **baixada),
        live(
            LIVE_VAZIA, "Analisada, e a IA não propôs nada", StatusProjeto.ANALISADO, 27, **baixada
        ),
        live("live-pronta", "Pronta para analisar", StatusProjeto.PRONTO, 26, **baixada),
        live("live-pendente", "Esperando o download", StatusProjeto.PENDENTE, 25),
        live(
            "live-baixando", "Baixando agora", StatusProjeto.BAIXANDO, 24, progresso_download=42.0
        ),
        live(
            "live-com-erro",
            _TITULO_LONGO,
            StatusProjeto.ERRO,
            23,
            erro_msg=ERRO_DA_LIVE,
        ),
    ]


def _corte(id_: str, numero: int, titulo: str, status: str, **mais) -> Corte:
    inicio = 300 * numero
    fim = inicio + _DURACAO_DO_BRUTO + 10
    return Corte(
        id=id_,
        projeto_id=LIVE,
        numero=numero,
        titulo_proposto=titulo,
        resumo="Um resumo curto do que o trecho diz.",
        tema_central="assunto do corte",
        justificativa="A fala fecha a ideia sozinha.",
        inicio_seg=inicio,
        fim_seg=fim,
        inicio_hms=_hms(inicio),
        fim_hms=_hms(fim),
        desvios=json.dumps(
            [
                {
                    "inicio_seg": inicio + 10,
                    "fim_seg": inicio + 20,
                    "inicio_hms": _hms(inicio + 10),
                    "fim_hms": _hms(inicio + 20),
                    "motivo": "[DESVIO] Sai do assunto",
                }
            ]
        ),
        status=status,
        **mais,
    )


def _cortes() -> list[Corte]:
    def com_bruto(id_: str) -> dict:
        return {
            "arquivo_clip_path": f"cortes/{id_}/clip_raw.mp4",
            "duracao_clip_seg": float(_DURACAO_DO_BRUTO),
            "transcricao_final": json.dumps(_legenda(0, _DURACAO_DO_BRUTO), ensure_ascii=False),
            "cenas_remotion": json.dumps(_cenas(), ensure_ascii=False),
        }

    def renderizado(id_: str) -> dict:
        return {**com_bruto(id_), "cenas_validadas": 1, "is_pos_producao": 1}

    def no_youtube(id_: str) -> dict:
        return {
            "youtube_video_id": id_[-11:],
            "youtube_url_publicado": f"https://youtu.be/{id_[-11:]}",
        }

    daqui_a_um_mes = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%dT15:00:00Z")
    return [
        _corte("corte-proposto", 1, "Proposto pela IA", StatusCorte.PROPOSTO),
        _corte("corte-aprovado", 2, _TITULO_LONGO, StatusCorte.APROVADO),
        _corte(FIRE, 3, "Com bruto e cenas", StatusCorte.APROVADO, is_fire=True, **com_bruto(FIRE)),
        _corte(CORTE_PRONTO, 4, "Pronto", StatusCorte.PROCESSADO, **renderizado(CORTE_PRONTO)),
        _corte(
            FIRE_PUBLICADO,
            5,
            "No ar",
            StatusCorte.PROCESSADO,
            is_fire=True,
            tiktok_publicado_em=_AGORA,
            **renderizado(FIRE_PUBLICADO),
            **no_youtube(FIRE_PUBLICADO),
        ),
        _corte(
            "corte-agendado",
            6,
            "Agendado",
            StatusCorte.PROCESSADO,
            youtube_scheduled_at=daqui_a_um_mes,
            **renderizado("corte-agendado"),
            **no_youtube("corte-agendado"),
        ),
        _corte("corte-riscado", 7, "Riscado", StatusCorte.REJEITADO),
        _corte(
            "corte-sem-shorts",
            8,
            "Fire sem nenhum short",
            StatusCorte.APROVADO,
            is_fire=True,
            **com_bruto("corte-sem-shorts"),
        ),
    ]


def _metadados(cortes: list[Corte]) -> list[MetadadoCorte]:
    return [
        MetadadoCorte(
            id=f"meta-{corte.id}",
            corte_id=corte.id,
            titulo_youtube=f"{corte.titulo_proposto[:60]} no YouTube",
            descricao_youtube="Descrição inventada.\n\nCom dois parágrafos.",
            tags_youtube=json.dumps(["teste", "corte", "live"]),
            texto_capa="TEXTO DA CAPA",
            thumbnail_path=f"cortes/{corte.id}/thumbnail.jpg",
        )
        for corte in cortes
        if corte.is_pos_producao
    ]


def _shorts() -> list[Short]:
    def short(corte_id: str, numero: int, nome: str, status: str) -> Short:
        id_ = f"short-{nome}"
        pronto = status == StatusShort.RENDERIZADO
        return Short(
            id=id_,
            corte_id=corte_id,
            numero=numero,
            titulo_sugerido=f"Short {nome.replace('-', ' ')}",
            inicio_seg=2.0 * numero,
            fim_seg=2.0 * numero + 20,
            gancho="Você sabia disso?",
            gancho_tela="VOCÊ SABIA?",
            score=8.0,
            justificativa="Abre com pergunta.",
            status=status,
            arquivo_short_path=f"cortes/{corte_id}/shorts/{id_}.mp4" if pronto else "",
        )

    return [
        short(FIRE, 1, "sugerido", StatusShort.SUGERIDO),
        short(FIRE, 2, "aprovado", StatusShort.APROVADO),
        short(FIRE, 3, "rejeitado", StatusShort.REJEITADO),
        short(FIRE, 4, "pronto-sem-rede", StatusShort.RENDERIZADO),
        short(FIRE, 5, "pronto-em-uma-rede", StatusShort.RENDERIZADO),
        short(FIRE_PUBLICADO, 1, "publicado-em-tudo", StatusShort.RENDERIZADO),
    ]


def _publicacoes() -> list[PublicacaoShort]:
    onde = {
        "short-pronto-em-uma-rede": _REDES_DO_SHORT[:1],
        "short-publicado-em-tudo": _REDES_DO_SHORT,
    }
    return [
        PublicacaoShort(
            id=f"pub-{short_id}-{rede}",
            alvo_id=short_id,
            plataforma=rede,
            estado="publicado",
            url=f"https://exemplo.test/{rede}",
            publicado_em=_AGORA,
        )
        for short_id, redes in onde.items()
        for rede in redes
    ]


def _ranking() -> list[LiveCandidata]:
    return [
        LiveCandidata(
            id=f"candidata-{n}",
            video_id=f"candidata{n:02d}",
            canal_origem="Canal de Teste",
            titulo=_TITULO_LONGO if n == 1 else f"Live candidata {n}",
            duracao_iso="PT2H10M",
            data_publicacao=_AGORA - timedelta(days=n),
            views=12_345 // n,
            likes=900 // n,
            comentarios=120 // n,
            pontuacao_total=0.9 / n,
        )
        for n in (1, 2, 3)
    ]


def _passagens() -> list[PassagemGuardada]:
    """Uma com fala longa e anotação, outra sem nada disso: os dois desenhos do cartão."""

    def passagem(id_: str, tema_id: str, inicio: float, **mais) -> PassagemGuardada:
        return PassagemGuardada(
            id=id_,
            tema_id=tema_id,
            video_id="live-de-tema",
            url_da_live="https://www.youtube.com/watch?v=live-de-tema",
            data_da_live="20261101",
            titulo_da_live=TITULO_DA_LIVE,
            inicio_seg=inicio,
            fim_seg=inicio + 20,
            **mais,
        )

    return [
        passagem("passagem-completa", "tema-curto", 80, fala=_TITULO_LONGO * 3, anotacao="Abre."),
        passagem("passagem-sem-fala", "tema-longo", 200),
    ]


def _montagem() -> Montagem:
    """Só cópias que já saíram do tema: a página Temas continua com as passagens dela."""

    def item(id_: str, live: str, inicio: int, **mais) -> ItemDaMontagem:
        video_id = f"{live[-11:]:_<11}"
        return ItemDaMontagem(
            passagem_id=id_,
            video_id=video_id,
            url_da_live=f"https://www.youtube.com/watch?v={video_id}",
            data_da_live="20261128",
            inicio_seg=inicio,
            fim_seg=inicio + 95,
            **mais,
        )

    fala = "fala inventada sobre o assunto do tema, "
    itens = [
        item(
            "montada-abre",
            LIVE,
            300,
            titulo_da_live=TITULO_DA_LIVE,
            fala=fala * 12,
            pergunta="Por que isso importa?",
            papel=PapelDaPassagem.ABERTURA,
        ),
        item("montada-sem-video", "live-que-saiu", 60, titulo_da_live=_TITULO_LONGO, fala=fala * 3),
        item(
            "montada-sem-titulo",
            LIVE_VAZIA,
            1200,
            titulo_da_live="",
            fala=fala,
            pergunta="E o que se faz com isso?",
            papel=PapelDaPassagem.CONCLUSAO,
        ),
    ]
    return Montagem(id="montagem", tema_id=TEMA, itens=itens_para_json(itens))


def _video(destino: Path, segundos: int, tamanho: str) -> None:
    """Imagem de teste do ffmpeg, com som. A taxa fixa passa de 1 MB, que é o piso do app."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    entradas = [
        *("-f", "lavfi", "-i", f"testsrc2=size={tamanho}:rate=24:duration={segundos}"),
        *("-f", "lavfi", "-i", f"sine=frequency=330:duration={segundos}"),
    ]
    codec = ["-c:v", "libx264", "-preset", "ultrafast", "-b:v", "1M", "-minrate", "1M"]
    codec += ["-maxrate", "1M", "-bufsize", "1M", "-pix_fmt", "yuv420p", "-c:a", "aac"]
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", *entradas, *codec, "-shortest", str(destino)],
        check=True,
        timeout=120,
    )


def _capa(destino: Path) -> None:
    from PIL import Image

    destino.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (1280, 720), (40, 90, 160)).save(destino)


def gravar_midia(projetos: Path) -> None:
    """Os arquivos que o banco diz existir: sem eles as telas mostram outro estado."""
    base = projetos / LIVE
    _video(base / "modelo.mp4", _DURACAO_DO_BRUTO, "640x360")
    _video(base / "modelo-vertical.mp4", 20, "360x640")
    for corte in _cortes():
        pasta = base / "cortes" / corte.id
        if corte.arquivo_clip_path:
            pasta.mkdir(parents=True, exist_ok=True)
            shutil.copy(base / "modelo.mp4", pasta / "clip_raw.mp4")
        if corte.is_pos_producao:
            (pasta / "upload_ready").mkdir(exist_ok=True)
            shutil.copy(base / "modelo.mp4", pasta / "upload_ready" / "video.mp4")
            _capa(pasta / "thumbnail.jpg")
            # O render final deixa esta cópia; quem sobe ao YouTube é a de cima (RN-51).
            shutil.copy(pasta / "thumbnail.jpg", pasta / "upload_ready" / "thumbnail.jpg")
    for short in _shorts():
        if short.arquivo_short_path:
            destino = base / short.arquivo_short_path
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(base / "modelo-vertical.mp4", destino)
    # A live inteira seria grande à toa: o player só precisa de um arquivo que toque.
    for live in _lives():
        if live.arquivo_video_path:
            (projetos / live.id).mkdir(parents=True, exist_ok=True)
            shutil.copy(base / "modelo.mp4", projetos / live.id / "video.mkv")


async def gravar_banco(db: AsyncSession) -> None:
    cortes = _cortes()
    shorts = _shorts()
    prontos = [s for s in shorts if s.arquivo_short_path]
    db.add_all(_lives())
    await db.flush()
    db.add_all(cortes)
    await db.flush()
    db.add_all([*_metadados(cortes), *shorts])
    await db.flush()
    db.add_all(
        MetadadoShort(id=f"meta-{s.id}", short_id=s.id, titulo_youtube=s.titulo_sugerido)
        for s in prontos
    )
    db.add_all([*_publicacoes(), *_ranking()])
    db.add_all(
        [
            Tema(id="tema-curto", nome="Platão", chave="platao"),
            Tema(id=TEMA, nome=_TITULO_LONGO[:80], chave="tema-longo"),
        ]
    )
    await db.flush()
    db.add_all([*_passagens(), _montagem()])
    await db.commit()
