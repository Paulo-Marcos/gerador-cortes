"""Router: os vídeos que o operador monta com as passagens de um tema (RN-66)."""

from app.domain.passagem.montagem import Escolha, PapelDaPassagem
from app.routers.resposta_api import RespostaApi
from app.services import montagens, video_da_montagem
from app.services.projeto_do_roteiro import SituacaoDoVideo
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

router = APIRouter()


class _DoServico(RespostaApi):
    model_config = ConfigDict(from_attributes=True)


class ItemDaMontagemResponse(_DoServico):
    passagem_id: str
    url_da_live: str
    # Vazios quando não se sabe.
    titulo_da_live: str
    data_da_live: str
    # Em segundos da live.
    inicio_seg: float
    fim_seg: float
    fala: str
    # A pergunta que esta passagem responde.
    pergunta: str
    papel: PapelDaPassagem | None


class VideoDoTemaResponse(_DoServico):
    projeto_id: str
    situacao: SituacaoDoVideo
    # Por que falhou; vazio nas outras situações.
    motivo: str
    # Falso quando o roteiro mudou depois de este vídeo ser gerado.
    do_roteiro_atual: bool
    # Enquanto monta: de 0 a 100, e o que está fazendo.
    progresso: float
    passo: str


class MontagemResponse(_DoServico):
    tema_id: str
    tema: str
    # Na ordem do vídeo.
    itens: list[ItemDaMontagemResponse]
    # Ids das passagens, do tema ou da montagem, cujo vídeo não está no disco.
    sem_video: list[str]
    # O vídeo deste roteiro ou, se ele ainda não tem um, o último que o tema gerou (RN-69).
    video: VideoDoTemaResponse | None = None
    # Ids das passagens de live com recorte de imagem diferente do que o vídeo recebe.
    outro_layout: list[str]
    # Quantos bytes a montagem pede livres no disco, e se hoje faltam.
    espaco_preciso: int
    falta_espaco: bool


class MontagemComecadaResponse(_DoServico):
    tema_id: str
    tema: str
    passagem_ids: list[str]


class MontagensResponse(_DoServico):
    montagens: list[MontagemComecadaResponse]


class EscolhaRequest(BaseModel):
    passagem_id: str
    pergunta: str = ""
    papel: PapelDaPassagem | None = None


class GravarMontagemRequest(BaseModel):
    # A lista inteira, na ordem do vídeo; vazia, a montagem deixa de existir.
    itens: list[EscolhaRequest]


class VideoDaMontagemResponse(_DoServico):
    projeto_id: str
    # O mesmo roteiro já tinha o seu projeto: nada foi criado.
    ja_existia: bool


@router.get("", response_model=MontagensResponse)
async def listar_montagens():
    """Os vídeos começados, o mexido por último primeiro."""
    return {"montagens": await montagens.listar()}


@router.get("/{tema_id}", response_model=MontagemResponse)
async def ler_montagem(tema_id: str):
    """A montagem do tema; sem itens se ela ainda não começou."""
    return await montagens.ler(tema_id)


@router.put("/{tema_id}", response_model=MontagemResponse)
async def gravar_montagem(tema_id: str, body: GravarMontagemRequest):
    """Troca o roteiro inteiro pelo que veio."""
    return await montagens.gravar(tema_id, [Escolha(**i.model_dump()) for i in body.itens])


@router.post("/{tema_id}/gerar", response_model=VideoDaMontagemResponse)
async def gerar_video(tema_id: str):
    """Começa a montar o vídeo do roteiro, num projeto novo; o mesmo roteiro não gera dois. RN-69."""
    return await video_da_montagem.gerar(tema_id)
