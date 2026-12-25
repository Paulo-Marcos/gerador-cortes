"""O que um lote É: as opções, os itens e o lote inteiro (D-564, D-908).

Saiu do `publicacao_lote` quando ele chegou ao teto de tamanho (D-771): lá
fica o que o lote FAZ — raias, estados, vigília —, aqui o que ele carrega.
São os dados que a raia lê e a tela recebe; de fora, só o canal ativo (RN-31).
"""

from __future__ import annotations

import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from app.core.channel_paths import active_channel_root
from app.domain.publicacao.agendamento import Agendamento
from app.domain.publicacao.envio import EnvioIncerto, EnvioNaoLiberado
from app.domain.publicacao.publicacao import LIMITES, Plataforma
from app.domain.publicacao.ritmo_publicacao import (
    ESTADOS_FORA_DA_RAIA,
    Cadencia,
    EstadoItem,
    cadencia_de,
)
from app.domain.publicacao.trava_de_capa import SemCapa


@dataclass(frozen=True)
class OpcoesDoLote:
    """As escolhas que mudam COMO cada plataforma é publicada (D-564).

    `tiktok_assistido` e `instagram_assistido` decidem o TRANSPORTE: com eles o
    robô abre o Chrome e sobe; sem eles, o lote só monta a pasta. Continuam
    sendo escolhas porque o assistido depende de seletores de páginas que não
    são nossas — no dia em que uma delas se redesenhar, desligar aquela devolve
    o caminho que funciona, sem derrubar a outra.

    São dois interruptores e não um justamente por isso: as duas páginas quebram
    em dias diferentes.

    `publicar_sozinho` decide QUEM aperta o botão, e vale para as duas. Desligado
    por padrão, e essa assimetria é intencional: até o clique tudo é reversível.
    """

    tiktok_assistido: bool = False
    instagram_assistido: bool = False
    publicar_sozinho: bool = False
    # D-580: quando o operador marca dia e hora, ela vale para o LOTE inteiro —
    # cada destino a honra do jeito que consegue (a API do YouTube com
    # `publishAt`, o robo do TikTok clicando no Studio) e os que nao conseguem
    # dizem isso em vez de engolir a data.
    agendamento: Agendamento | None = None
    # D-590: sobe de novo o que já foi publicado. Existe porque "já subiu" não
    # quer dizer "subiu certo" — um short com a capa errada no ar precisa voltar
    # para a fila. Desligado por padrão: republicar em silêncio duplicaria vídeo.
    republicar: bool = False
    # RN-51: leva também o vídeo sem capa. Desligado, ele é pulado com o motivo.
    sem_capa: bool = False


class LoteEmAndamento(RuntimeError):
    """Já existe um lote rodando — e um operador só não publica dois ao mesmo tempo."""


@dataclass
class ItemDoLote:
    """Um vídeo indo para UMA plataforma. A unidade de trabalho da raia."""

    alvo_tipo: str
    alvo_id: str
    plataforma: Plataforma
    rotulo: str
    """O título do short, para a tela não mostrar um uuid."""
    registro_id: str
    estado: EstadoItem = EstadoItem.AGUARDANDO
    detalhe: str = ""
    url: str = ""
    modo: str = ""
    """Como o destino o entrega (`ModoPublicacao`); vazio até a vez dele (RN-55)."""
    # D-591: o sinal que tira a raia da vigília do robô. Sem ele, "cancelar" e
    # "publiquei" mudavam o estado, mas a raia seguia presa esperando a aba — e
    # os itens seguintes ficavam parados por até meia hora.
    #
    # `threading` e não `asyncio`: quem lê o sinal é a vigília, que roda num
    # thread (Playwright síncrono, D-369).
    espera: threading.Event = field(default_factory=threading.Event, repr=False, compare=False)
    # D-908: a data DESTE item, quando o lote foi distribuído pela janela do
    # canal. `None` cai na data única do lote (`OpcoesDoLote.agendamento`), ou
    # em "agora" quando nem ela existe.
    agendamento: Agendamento | None = None
    # D-1281: por que este item saiu na hora apesar da data (o Reels longo, RN-46).
    na_hora_porque: str = ""
    senha: int | None = None
    """RN-67: só no vídeo que já subia quando o lote foi criado; os outros a tiram na vez."""

    def agendamento_efetivo(self, do_lote: Agendamento | None) -> Agendamento | None:
        """A data que vale para este item: a dele, a do lote inteiro, ou nenhuma se a largou."""
        if self.na_hora_porque:
            return None
        return self.agendamento or do_lote

    def publicar_na_hora(self, motivo: str) -> None:
        """O destino largou a data deste item (D-1281); `motivo` vazio não muda nada.

        A data sai do item, e o próximo `_mudar` a tira do banco: o "agendado para"
        some da tela, e o próximo lote não parte de um horário que não existiu
        (`ultimo_agendado`). O "sua vez" passa a mandar clicar em Publicar.
        """
        if motivo:
            self.agendamento = None
            self.na_hora_porque = motivo

    def recado_de_publicado(self) -> str:
        """O detalhe do item no ar; o que largou a data diz que saiu na hora, e por quê."""
        rotulo = LIMITES[self.plataforma].rotulo
        if self.na_hora_porque:
            return f"publicado na hora no {rotulo} — {self.na_hora_porque}"
        return f"publicado no {rotulo}"

    def agendado_para_utc(self) -> datetime | None:
        """O instante em UTC sem fuso, como o banco guarda as outras datas."""
        if self.agendamento is None:
            return None
        return self.agendamento.quando.astimezone(UTC).replace(tzinfo=None)

    def como_dict(self) -> dict:
        return {
            "alvo_tipo": self.alvo_tipo,
            "alvo_id": self.alvo_id,
            "plataforma": self.plataforma.value,
            "plataforma_rotulo": LIMITES[self.plataforma].rotulo,
            "rotulo": self.rotulo,
            "estado": self.estado.value,
            "detalhe": self.detalhe,
            "url": self.url,
            "agendado_para": self.agendamento.legivel() if self.agendamento else "",
        }


@dataclass
class Lote:
    """O lote inteiro: os itens, as raias e o que já parou."""

    id: str
    criado_em: datetime
    itens: list[ItemDoLote] = field(default_factory=list)
    opcoes: OpcoesDoLote = field(default_factory=OpcoesDoLote)
    cancelado: bool = False
    avisos: dict[str, str] = field(default_factory=dict)
    """Por plataforma: por que a raia parou antes do fim (cota, sessão, layout)."""
    canal: Path = field(default_factory=lambda: active_channel_root())
    """O canal ativo quando o lote nasceu, o que o operador escolheu (RN-31)."""

    @property
    def trocou_de_canal(self) -> bool:
        """O login de cada envio é o do canal ativo: trocado, o que falta sairia no outro."""
        return active_channel_root() != self.canal

    def da_plataforma(self, plataforma: Plataforma) -> list[ItemDoLote]:
        return [i for i in self.itens if i.plataforma is plataforma]

    @property
    def plataformas(self) -> list[Plataforma]:
        """Na ordem canônica, e sem repetir."""
        return [p for p in Plataforma if any(i.plataforma is p for i in self.itens)]

    @property
    def terminou(self) -> bool:
        return all(i.estado in ESTADOS_FORA_DA_RAIA for i in self.itens)

    def como_dict(self) -> dict:
        return {
            "lote_id": self.id,
            "criado_em": self.criado_em.isoformat(),
            "cancelado": self.cancelado,
            "terminou": self.terminou,
            "tiktok_assistido": self.opcoes.tiktok_assistido,
            "instagram_assistido": self.opcoes.instagram_assistido,
            "publicar_sozinho": self.opcoes.publicar_sozinho,
            "raias": [
                {
                    "plataforma": p.value,
                    "rotulo": LIMITES[p].rotulo,
                    "exige_humano": cadencia_de(p).exige_humano,
                    "aviso": self.avisos.get(p.value, ""),
                    "itens": [i.como_dict() for i in self.da_plataforma(p)],
                }
                for p in self.plataformas
            ],
        }


# D-908: a data de cada (alvo, plataforma) quando o lote foi distribuído pela
# janela do canal. `None` é o lote de sempre: uma data só, ou nenhuma.
AgendaDoLote = dict[tuple[str, str], Agendamento | None]
SEM_DATA_NA_AGENDA = "sem data na agenda: ajuste a linha ou publique em outro lote"


def agendamento_do_item(
    agenda: AgendaDoLote | None, alvo_id: str, plataforma: Plataforma
) -> Agendamento | None:
    if agenda is None:
        return None
    return agenda.get((alvo_id, plataforma.value))


# Frases prontas: o texto do estado é a única coisa que o operador tem para saber o que
# fazer a seguir.
NAO_DEU_PARA_CONFIRMAR = (
    "nao consegui confirmar a publicacao (a aba pode ter sido fechada); "
    "marque aqui se voce publicou"
)
NAO_DEU_PARA_CONFERIR = (
    "o robo clicou no botao final e nao consegui confirmar; confira no perfil ou, "
    "se tinha data, na lista de agendados, e marque aqui antes de subir de novo"
)
CONFERINDO_O_ANTERIOR = "conferindo a aba do envio anterior — o post pode ter saido"
JA_PUBLICADO = "ja publicado antes"
RECADO_DA_ABA = "a aba esta pronta no Chrome — confira e clique em Publicar"
RECADO_DA_ABA_COM_DATA = "a aba esta pronta no Chrome — confira a data e clique no botao final"


def escolher_recado_da_aba(agendamento: Agendamento | None) -> str:
    """O que o operador faz com a aba pronta: com data, o botão final muda de nome.

    É "Schedule" no Business Suite; nas outras redes o nome não foi medido.
    """
    return RECADO_DA_ABA_COM_DATA if agendamento else RECADO_DA_ABA


def estado_da_falha(exc: Exception) -> EstadoItem:
    """O recusado sem enviar é pulado (RN-51, RN-67); o incerto, o operador confere; o resto é erro.

    O erro do robô para a raia.
    """
    if isinstance(exc, SemCapa | EnvioNaoLiberado):
        return EstadoItem.PULADO
    return EstadoItem.CONFERIR if isinstance(exc, EnvioIncerto) else EstadoItem.ERRO


def recado_do_pacote(resultado: dict, ritmo: Cadencia) -> str:
    """O que o operador faz agora, com o pacote já montado."""
    pasta = str(resultado.get("pasta", ""))
    recado = f"pacote pronto em {pasta}" if pasta else f"pacote do {ritmo.rotulo} pronto"
    return com_avisos(recado, resultado.get("avisos") or [])


def com_avisos(recado: str, avisos: Sequence[str]) -> str:
    """O recado do item, seguido dos avisos quando há — ou só os avisos."""
    juntos = "; ".join(str(a) for a in avisos)
    if not juntos:
        return recado
    return f"{recado} — {juntos}" if recado else juntos
