"""Schemas de resposta das rotas de exportação (D-722).

Descrevem o que as rotas de `routers/export.py` devolvem — não o tipo que a tela
escreveu à mão. O `response_model` FILTRA: campo omitido aqui seria cortado.
"""

from typing import Literal

from app.routers.resposta_api import RespostaApi, RespostaComCamposOpcionais
from app.routers.shorts_schemas import PedidoDePublicacao
from app.services.jobs_globais import EstadoJob
from pydantic import BaseModel
from pydantic.json_schema import SkipJsonSchema


class FiltroExport(RespostaApi):
    """Um filtro de cinema do render (`FILTROS_CINEMA`)."""

    id: str
    nome: str
    descricao: str
    tem_filtro_visual: bool


class FiltrosResponse(RespostaApi):
    filtros: list[FiltroExport]


class VersaoExport(RespostaComCamposOpcionais):
    """Uma versão do corte com um filtro aplicado (multiversão).

    Os campos vêm da pasta da versão; `preview` vem do `meta.json` que o
    processamento grava ao lado do vídeo, e só existe quando o arquivo existe.
    """

    filtro: str
    nome: str
    descricao: str
    e_preview: bool
    completo_disponivel: bool
    tamanho_mb: float
    preview: bool | None = None


class VersoesResponse(RespostaApi):
    corte_id: str
    versoes: list[VersaoExport]


class MultiversionResponse(RespostaApi):
    """A geração roda em segundo plano; a resposta só confirma o disparo."""

    message: str
    filtros: list[str]


# ─── Status de exportação do projeto ─────────────────────────────────────────


class StatusExportCorte(RespostaApi):
    """Onde cada corte aprovado está no caminho até a publicação."""

    corte_id: str
    numero: int
    titulo: str | None
    raw_pronto: bool
    grade_pronta: bool
    overlays_prontos: bool
    video_pronto: bool
    thumbnail_pronta: bool
    metadados_completos: bool
    pronto_publicar: bool
    titulo_youtube: str | None
    descricao_youtube: str | None
    thumbnail_path: str | None
    youtube_video_id: str
    youtube_url_publicado: str
    youtube_scheduled_at: str
    cenas_geradas: bool
    # D-1037: rodando agora, pelo clique ou pela cadeia do bruto.
    cenas_em_geracao: bool = False
    cenas_validadas: bool
    # D-516: "" = o operador ainda não disse que subiu no TikTok.
    tiktok_publicado_em: str


class StatusExportResponse(RespostaApi):
    projeto_id: str
    cortes: list[StatusExportCorte]


class StatusCorteBrutoResponse(RespostaApi):
    """A tarefa de gerar o bruto do corte (`nao_iniciado` quando nunca rodou)."""

    corte_id: str
    status: str
    clip_path: str | None
    clip_gerado: bool
    bruto_defasado: bool = False
    # RN-64: o que mudou depois do bruto foi a sincronia (a dos trechos fica no de cima).
    sincronia_mudou: bool = False


# ─── Publicação ──────────────────────────────────────────────────────────────


class YouTubeUploadRequest(PedidoDePublicacao):
    scheduled_at: str | None = None


class MarcarPublicadoRequest(BaseModel):
    youtube_url: str


class RetencaoArquivos(RespostaApi):
    """O que a limpeza de mídia fez depois do upload (D-456)."""

    liberado_mb: float
    retido_mb: float
    removidos: list[str]
    preservados: list[str]
    pulados: list[str]
    erros: list[str]


class YouTubeUploadResponse(RespostaComCamposOpcionais):
    """Upload novo, ou o corte que já estava publicado (`mensagem` explica). O
    erro não chega aqui: a rota o devolve como 500."""

    status: str
    video_id: str
    url: str
    scheduled_at: str | None
    mensagem: str | None = None
    retencao_arquivos: RetencaoArquivos | None = None


class MarcarPublicadoResponse(RespostaApi):
    """O vídeo conferido no canal autenticado e gravado no corte."""

    status: str
    video_id: str
    url: str
    titulo: str
    privacy_status: str
    upload_status: str
    scheduled_at: str
    mensagem: str


class LiberarPublicacaoResponse(RespostaApi):
    """A marca de um destino desfeita (D-566) — só a memória do app, nada lá fora."""

    status: str
    corte_id: str
    destino: str
    rotulo: str
    liberado: bool
    campos_limpos: list[str]
    video_pronto: bool
    mensagem: str


class AgendaDoUpload(RespostaApi):
    corte_id: str
    scheduled_at: str | None


class BulkYoutubeResponse(RespostaApi):
    message: str
    agenda: list[AgendaDoUpload]


class FilaDaPosProducao(RespostaApi):
    total: int
    processando: int
    aguardando: int
    concluidos: int
    erros: int
    ativo: bool


class FilaDoYoutube(RespostaApi):
    total: int
    processando: int
    concluidos: int
    erros: int
    ativo: bool


class JobDaFila(RespostaApi):
    """Um trabalho pesado, já com o contexto que a fila mostra (D-417)."""

    id: str
    tipo: str
    familia: Literal["ia", "midia", "publicacao"]
    rotulo_tipo: str
    corte_id: str
    projeto_id: str
    # Nulo quando o job é do projeto inteiro, não de um corte.
    corte_numero: int | None
    projeto_titulo: str
    estado: EstadoJob
    # int | float: o progresso do render pode vir fracionado.
    progresso: int | float
    etapa: str
    erro: str
    # D-1146: a capa do corte (relativa à pasta do projeto, servida em `/videos/…`).
    # Nula sem capa ainda ou em job do projeto inteiro.
    thumbnail_path: str | None


class FilaGlobalResponse(RespostaApi):
    pos_producao: FilaDaPosProducao
    upload_youtube: FilaDoYoutube
    jobs: list[JobDaFila]


class JobCanceladoResponse(RespostaComCamposOpcionais):
    """D-426. Cancelar um item da pós também encerra o ffmpeg que o backend
    disparou (D-647) — só esse ramo manda `processos_encerrados`."""

    job_id: str
    cancelado: bool
    jobs_worker_avisados: int
    processos_encerrados: int | SkipJsonSchema[None] = None
