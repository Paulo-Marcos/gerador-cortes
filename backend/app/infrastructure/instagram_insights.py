"""O que o app LÊ do Instagram: a lista de Reels da conta e os números deles (RN-87).

Só requisições GET. A lista pede a mesma permissão da publicação; os números pedem a de
insights (`instagram_business_manage_insights`), que o token antigo pode não ter.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from app.infrastructure.instagram_graph import ErroDoInstagram, _api, _cliente, _resposta

_POR_PAGINA = 50
# Freio contra uma paginação que não termina: 1.000 posts em 30 dias não existem aqui.
_MAXIMO_DE_PAGINAS = 20

# Os códigos de erro da Graph API que mudam o que a tela diz.
_SEM_PERMISSAO = {10, *range(200, 300)}
_TOKEN_INVALIDO = 190
_LIMITE_DE_USO = {4, 17, 32, 613}

_METRICAS = {
    "views": "views",
    "reach": "alcance",
    "likes": "curtidas",
    "comments": "comentarios",
    "shares": "compartilhamentos",
    "saved": "salvos",
}


@dataclass(frozen=True)
class ReelNaConta:
    midia_id: str
    permalink: str
    publicado_em: datetime  # UTC, sem fuso, como no banco


def falta_a_permissao(erro: ErroDoInstagram) -> bool:
    """Os códigos com que a Graph API diz "este token não pode isso"."""
    return erro.codigo in _SEM_PERMISSAO


def token_recusado(erro: ErroDoInstagram) -> bool:
    """Token vencido, revogado ou malformado."""
    return erro.codigo == _TOKEN_INVALIDO


def limite_de_uso(erro: ErroDoInstagram) -> bool:
    """A Meta pediu para parar de perguntar por um tempo."""
    return erro.codigo in _LIMITE_DE_USO


def _hora_utc(texto: str) -> datetime:
    return datetime.fromisoformat(texto).astimezone(UTC).replace(tzinfo=None)


def _e_reel(post: dict) -> bool:
    # O `media_product_type` diria direto, mas não é certo que exista no login do Instagram.
    return post.get("media_type") == "VIDEO" and "/reel/" in str(post.get("permalink") or "")


def _ler_post(post: dict) -> tuple[datetime, ReelNaConta | None] | None:
    """A data do post e, se for um Reel, ele; `None` no que veio fora do formato.

    Um post estranho não pode parar a rodada: os outros perderiam a leitura do dia.
    """
    try:
        quando = _hora_utc(post["timestamp"])
        reel = _e_reel(post) and ReelNaConta(str(post["id"]), str(post["permalink"]), quando)
    except (KeyError, TypeError, ValueError):
        return None
    return quando, reel or None


def reels_desde(token: str, conta: str, desde: datetime) -> list[ReelNaConta]:
    """Os Reels da conta que foram ao ar a partir de `desde` (UTC), do mais novo ao mais velho."""
    reels: list[ReelNaConta] = []
    parametros: dict[str, str | int] = {
        "fields": "id,media_type,permalink,timestamp",
        "limit": _POR_PAGINA,
    }
    with _cliente(token) as http:
        for _ in range(_MAXIMO_DE_PAGINAS):
            corpo = _resposta(http.get(_api(token, f"{conta}/media"), params=parametros))
            lidos = [lido for post in corpo.get("data") or [] if (lido := _ler_post(post))]
            reels += [reel for quando, reel in lidos if reel and quando >= desde]
            # Só o cursor: o `paging.next` traz o token na URL, e o `httpx` loga URLs.
            paginacao = corpo.get("paging") or {}
            cursor = (paginacao.get("cursors") or {}).get("after")
            passou = any(quando < desde for quando, _ in lidos)
            if passou or not paginacao.get("next") or not cursor:
                break
            parametros["after"] = cursor
    return reels


def _valor(metrica: dict) -> int | None:
    valores = metrica.get("values") or [metrica.get("total_value") or {}]
    valor = valores[0].get("value")
    return valor if isinstance(valor, int) else None


def numeros_do_reel(token: str, midia_id: str) -> dict[str, int | None]:
    """Os totais do Reel até agora, com os nomes do app; a métrica que não veio fica de fora."""
    with _cliente(token) as http:
        corpo = _resposta(
            http.get(_api(token, f"{midia_id}/insights"), params={"metric": ",".join(_METRICAS)})
        )
    return {
        _METRICAS[metrica["name"]]: _valor(metrica)
        for metrica in corpo.get("data") or []
        if metrica.get("name") in _METRICAS
    }
