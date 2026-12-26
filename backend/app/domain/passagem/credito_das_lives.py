"""O crédito das lives de um vídeo montado, para a descrição do YouTube (RN-71)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.url_do_youtube import id_do_video, url_canonica_do_video
from app.domain.passagem.montagem import ItemDaMontagem

# A API do YouTube conta bytes, e cada letra acentuada são dois.
BYTES_DA_DESCRICAO = 5000
# Onde o texto de créditos do canal espera o link; no vídeo montado, entra a lista.
LUGAR_DO_LINK = "{link_live}"

_DIGITOS_DA_DATA = 8


@dataclass(frozen=True)
class LiveDeOrigem:
    video_id: str
    titulo: str
    data: str
    # Vazia quando o id não é de um vídeo do YouTube: não há link que abra a live.
    url: str
    # Em que segundo da live começa cada passagem dela, na ordem do vídeo.
    inicios: list[int] = field(default_factory=list)

    @property
    def nome(self) -> str:
        """`Título (28/11/2026)`, sem o que o YouTube recusa ou leria como capítulo."""
        titulo = re.sub(r"[<>]", "", self.titulo)
        # "20:00" na descrição é marca de tempo, e a lista viraria capítulos do vídeo.
        titulo = " ".join(re.sub(r"(?<=\d):(?=\d{2})", "h", titulo).split())
        d = self.data
        data = f"{d[6:]}/{d[4:6]}/{d[:4]}" if len(d) == _DIGITOS_DA_DATA and d.isdigit() else ""
        if titulo and data:
            return f"{titulo} ({data})"
        return titulo or (f"Live de {data}" if data else "Live sem título")


def lives_de_origem(itens: Sequence[ItemDaMontagem]) -> list[LiveDeOrigem]:
    """Cada live uma vez, na ordem em que aparece. Sai da cópia: a live pode já ter saído do app."""
    lives: dict[str, LiveDeOrigem] = {}
    for item in itens:
        live = lives.setdefault(
            item.video_id,
            LiveDeOrigem(
                item.video_id, item.titulo_da_live, item.data_da_live, _url(item.video_id)
            ),
        )
        if int(item.inicio_seg) not in live.inicios:
            live.inicios.append(int(item.inicio_seg))
    return list(lives.values())


def _url(video_id: str) -> str:
    try:
        return url_canonica_do_video(video_id)
    except PedidoInvalido:
        return ""


def creditar(modelo: str, lives: Sequence[LiveDeOrigem], cabe: int) -> str:
    """O texto de créditos do canal com a lista das lives, em até `cabe` bytes.

    Se não couber, saem primeiro os links das outras passagens de cada live, depois os
    títulos, e por fim as últimas lives: a tela diz quais ficaram sem crédito.
    """
    for linhas in _do_completo_ao_minimo(lives):
        texto = _encaixar(modelo, linhas)
        if len(texto.encode()) <= cabe:
            return texto
    return ""


def _do_completo_ao_minimo(lives: Sequence[LiveDeOrigem]):
    yield [linha for live in lives for linha in _linhas(live)]
    yield [_linhas(live)[0] for live in lives]
    so_links = [_link(live, live.inicios[0]) if live.url else live.nome for live in lives]
    for quantas in range(len(so_links), 0, -1):
        yield so_links[:quantas]


def _link(live: LiveDeOrigem, inicio: int) -> str:
    return f"{live.url}&t={inicio}s"


def _linhas(live: LiveDeOrigem) -> list[str]:
    if not live.url:
        return [live.nome]
    primeiro, *outros = [_link(live, inicio) for inicio in live.inicios]
    return [f"{live.nome}: {primeiro}", *outros]


def _encaixar(modelo: str, linhas: Sequence[str]) -> str:
    """A lista em linhas só dela, no lugar do link; sem esse lugar, depois do texto do canal."""
    lista = "\n".join(linhas)
    if LUGAR_DO_LINK not in modelo:
        return "\n".join(parte for parte in (modelo.format().rstrip(), lista) if parte)
    antes, depois = (parte.format(link_live="") for parte in modelo.split(LUGAR_DO_LINK, 1))
    if antes.strip() and not antes.endswith("\n"):
        antes = antes.rstrip() + "\n"
    if depois and not depois.startswith("\n"):
        depois = "\n" + depois.lstrip()
    return antes + lista + depois


def sem_credito(lives: Sequence[LiveDeOrigem], descricao: str) -> list[str]:
    """As lives que a descrição não credita com um link. A ainda vazia não deve nada: o
    crédito entra quando ela for gerada."""
    if not descricao.strip():
        return []
    creditadas = _ids_dos_links(descricao)
    return [live.nome for live in lives if live.video_id not in creditadas]


def _ids_dos_links(descricao: str) -> set[str]:
    achados = set()
    for endereco in re.findall(r"(?:https?://)?(?:[\w-]+\.)*youtu(?:\.be|be\.com)/\S+", descricao):
        try:
            # O link pode fechar a frase: "...dQw4w9WgXcQ!" ou "(...dQw4w9WgXcQ)."
            achados.add(id_do_video(re.sub(r"[^\w-]+$", "", endereco)))
        except PedidoInvalido:
            continue
    return achados
