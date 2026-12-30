"""Schemas de resposta do lote de publicação (D-564, D-908).

Saíram de `shorts_schemas` quando ele chegou ao teto de tamanho (D-771). O
`response_model` FILTRA: campo omitido aqui seria cortado da resposta.
"""

from app.domain.publicacao.erro_do_robo import CategoriaDoErro
from app.domain.publicacao.pendencia import SituacaoDaPendencia
from app.domain.publicacao.ritmo_publicacao import EstadoItem
from app.routers.resposta_api import RespostaApi


class ItemDoLote(RespostaApi):
    alvo_tipo: str
    alvo_id: str
    plataforma: str
    plataforma_rotulo: str
    rotulo: str
    estado: EstadoItem
    detalhe: str
    url: str
    # D-908: a data marcada para ESTE item, legível ("12/10/2026 as 18:00"), ou vazio.
    agendado_para: str


class RaiaDoLote(RespostaApi):
    plataforma: str
    rotulo: str
    exige_humano: bool
    aviso: str
    itens: list[ItemDoLote]


class LoteDePublicacao(RespostaApi):
    """A publicação em lote, rede a rede (D-617)."""

    lote_id: str
    criado_em: str
    cancelado: bool
    terminou: bool
    tiktok_assistido: bool
    instagram_assistido: bool
    publicar_sozinho: bool
    raias: list[RaiaDoLote]


class LoteAtualResponse(RespostaApi):
    lote: LoteDePublicacao | None


class LoteCanceladoResponse(RespostaApi):
    cancelado: bool
    lote: LoteDePublicacao | None


class LoteConfirmadoResponse(RespostaApi):
    confirmado: bool


class LinhaDaAgenda(RespostaApi):
    """Um item do lote e a data que a janela do canal propõe para ele (D-908)."""

    alvo_tipo: str
    alvo_id: str
    plataforma: str
    # `AAAA-MM-DDTHH:MM` no fuso local, ou vazio quando não há data.
    agendar_para: str
    # Força do público na hora proposta: forte, medio ou fraco; vazio sem data.
    intensidade: str
    # Por que ficou sem data: não coube no horizonte da plataforma.
    motivo: str


class FilaDoDestino(RespostaApi):
    """Como está a fila de uma rede, e se o ritmo subiu para baixá-la (RN-84)."""

    plataforma: str
    grande: bool
    frase: str


class AgendaPrevistaResponse(RespostaApi):
    itens: list[LinhaDaAgenda]
    # Só vem quando a tela pede (`com_filas`).
    filas: list[FilaDoDestino] = []


class FilasResponse(RespostaApi):
    filas: list[FilaDoDestino]


class PendenciaDePublicacao(RespostaApi):
    """Um envio que parou antes de "publicado", com a idade dele (RN-54)."""

    id: str
    lote_id: str
    alvo_tipo: str
    alvo_id: str
    plataforma: str
    plataforma_rotulo: str
    rotulo: str
    estado: EstadoItem
    detalhe: str
    agendado_para: str
    # Dias completos desde que entrou no lote; a retomada não a zera.
    idade_dias: int
    retomada: bool
    situacao: SituacaoDaPendencia


class PendenciasResponse(RespostaApi):
    prazo_dias: int
    # O que a fila mostra, da mais antiga para a mais nova.
    vivas: list[PendenciaDePublicacao]
    # Vencidas e dispensadas, da mais nova para a mais antiga: saem da vista, e voltam.
    fora: list[PendenciaDePublicacao]


class SemanaDeErros(RespostaApi):
    """Uma semana de erros do robô, de segunda a domingo (RN-55)."""

    # `AAAA-MM-DD`, no fuso do operador.
    inicio: str
    fim: str
    # Todas as categorias, com zero nas que não apareceram.
    por_categoria: dict[CategoriaDoErro, int]
    total: int
    # O navegador não abriu e a segunda tentativa abriu: fora do total.
    resolvidos_sozinhos: int


class ErroDoRobo(RespostaApi):
    # `AAAA-MM-DDTHH:MM`, no fuso do operador.
    ocorrido_em: str
    alvo_id: str
    plataforma_rotulo: str
    # Vazio quando o vídeo foi apagado do app.
    rotulo: str
    categoria: CategoriaDoErro
    mensagem: str
    resolvido_sozinho: bool


class ErrosDoRoboResponse(RespostaApi):
    # Da semana atual para trás.
    semanas: list[SemanaDeErros]
    # Do mais novo para o mais antigo.
    recentes: list[ErroDoRobo]
