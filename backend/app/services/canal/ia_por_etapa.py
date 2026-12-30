"""RN-89: a IA de cada etapa no canal ativo, com os nomes que a tela mostra.

`escolher` é o lugar ÚNICO onde um pedido sem IA vira uma: rota, gesto automático e lote
passam por ele. Quem escreve "claude" como padrão por conta própria desliga a escolha do
operador em silêncio (`tests/test_ia_por_etapa.py` reprova).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.core import channel_paths
from app.domain.compartilhado import ia_por_etapa as dominio
from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.compartilhado.ia_por_etapa import PADRAO, Etapa, IasPorEtapa, opcoes_de
from app.domain.compartilhado.provider_ia import ProviderIA
from app.infrastructure import modelos_ia_store


@dataclass(frozen=True)
class EtapaNaTela:
    etapa: Etapa
    grupo: str
    rotulo: str
    descricao: str


_LIVE, _CORTE, _SHORTS, _CANAL = "Live", "Corte", "Shorts", "Canal e app"

# Ordem = ordem da tela, que é a do trabalho.
ETAPAS: tuple[EtapaNaTela, ...] = (
    EtapaNaTela(
        Etapa.ANALISE,
        _LIVE,
        "Análise da live",
        "Lê a live inteira e propõe os cortes. Com as duas, os que se sobrepõem viram um só.",
    ),
    EtapaNaTela(
        Etapa.TRECHOS,
        _LIVE,
        "Trechos a remover",
        "Marca em cada corte o que foge do assunto. Pela IA que propôs: vale na análise da "
        "live; no botão do editor e no de todos os cortes, é o Claude.",
    ),
    EtapaNaTela(
        Etapa.ASSUNTOS,
        _LIVE,
        "Assuntos da live",
        "Separa a live em assuntos, no mapa do editor. Se a escolhida falhar, a outra faz.",
    ),
    EtapaNaTela(
        Etapa.AVALIACAO_DO_BRUTO,
        _CORTE,
        "Nota do bruto",
        "Dá as estrelas do bruto e aponta as emendas ruins, ao fim de cada geração.",
    ),
    EtapaNaTela(
        Etapa.CENAS,
        _CORTE,
        "Cenas",
        "Cria os cards que aparecem sobre o vídeo. O ajuste de uma cena só usa sempre a IA "
        "que criou o plano dela.",
    ),
    EtapaNaTela(
        Etapa.METADADOS,
        _CORTE,
        "Metadados e capítulos",
        "Escreve título, descrição e tags do YouTube, e acha o lugar dos capítulos.",
    ),
    EtapaNaTela(
        Etapa.THUMBNAIL,
        _CORTE,
        "Prompt da thumbnail",
        "Escreve o pedido da capa do YouTube. Não desenha a imagem.",
    ),
    EtapaNaTela(
        Etapa.CAPA_TIKTOK,
        _CORTE,
        "Capa do TikTok",
        "Escreve a etiqueta e o pedido da arte, logo depois do prompt da thumbnail.",
    ),
    EtapaNaTela(
        Etapa.SHORTS,
        _SHORTS,
        "Propor shorts",
        "Escolhe os trechos verticais de um Fire, ao fim da geração do bruto.",
    ),
    EtapaNaTela(
        Etapa.GANCHO, _SHORTS, "Gancho do short", "Sugere as frases que abrem o short na tela."
    ),
    EtapaNaTela(
        Etapa.POST_DO_SHORT,
        _SHORTS,
        "Post do short",
        "Escreve título, descrição e hashtags; também sozinha, no Finalizar.",
    ),
    EtapaNaTela(
        Etapa.CAPA_DO_SHORT,
        _SHORTS,
        "Prompt da capa do short",
        "Escreve o pedido da arte da capa. Não desenha a imagem.",
    ),
    EtapaNaTela(
        Etapa.PADROES_DE_THUMBNAIL,
        _CANAL,
        "Padrões de thumbnail",
        "Lê as capas mais bem avaliadas e propõe um ajuste na skill do capista.",
    ),
    EtapaNaTela(
        Etapa.SENTIMENTO,
        _CANAL,
        "Sentimento do ranking",
        "Dá a nota dos comentários no ranking de lives: uma chamada por live.",
    ),
    EtapaNaTela(
        Etapa.NOVIDADES,
        _CANAL,
        "Tradução das novidades",
        "Traduz para o português o que mudou no app.",
    ),
)


@dataclass(frozen=True)
class EscolhaDescrita:
    na_tela: EtapaNaTela
    valor: str
    padrao: str
    opcoes: tuple[str, ...]
    # Quem atende o clique sem escolha: é ela que os botões da etapa destacam.
    ia_do_clique: ProviderIA


def _db_e_canal(db_path: Path | None, channel_id: str | None) -> tuple[Path, str]:
    db = db_path if db_path is not None else channel_paths.settings_db_path()
    cid = channel_id if channel_id is not None else channel_paths.active_channel_root().name
    return db, cid


def ler(*, db_path: Path | None = None, channel_id: str | None = None) -> IasPorEtapa:
    """As escolhas vigentes do canal ativo, completas com o padrão de fábrica."""
    return dominio.completar(
        modelos_ia_store.ler(*_db_e_canal(db_path, channel_id), "ia_por_etapa")
    )


def escolher(etapa: Etapa, pedida: ProviderIA | None = None) -> ProviderIA:
    """A IA que o operador pediu neste clique; sem pedido, a da etapa."""
    return pedida or ler().da(etapa)


def descrever(
    *, db_path: Path | None = None, channel_id: str | None = None
) -> list[EscolhaDescrita]:
    ias = ler(db_path=db_path, channel_id=channel_id)
    return [
        EscolhaDescrita(
            na_tela,
            ias.escolhas[na_tela.etapa],
            PADRAO[na_tela.etapa],
            opcoes_de(na_tela.etapa),
            ias.da(na_tela.etapa),
        )
        for na_tela in ETAPAS
    ]


def definir(
    escolhas: dict[str, str], *, db_path: Path | None = None, channel_id: str | None = None
) -> list[EscolhaDescrita]:
    """Grava as escolhas (merge sobre as atuais). Valor vazio volta ao padrão de fábrica."""
    conhecidas = {etapa.value: etapa for etapa in Etapa}
    for chave, valor in escolhas.items():
        if chave not in conhecidas:
            raise PedidoInvalido(f"Etapa de IA desconhecida: {chave}")
        if valor and valor not in opcoes_de(conhecidas[chave]):
            raise PedidoInvalido(f"A etapa {chave} não aceita {valor!r}.")
    db, cid = _db_e_canal(db_path, channel_id)
    atuais = {**modelos_ia_store.ler(db, cid, "ia_por_etapa"), **escolhas}
    modelos_ia_store.gravar(db, cid, dominio.so_o_que_difere(atuais), "ia_por_etapa")
    return descrever(db_path=db, channel_id=cid)
