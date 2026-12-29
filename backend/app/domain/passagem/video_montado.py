"""O vídeo feito do roteiro de uma montagem: onde cada passagem cai nele (RN-69)."""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from itertools import accumulate

from app.domain.compartilhado.erros import PedidoInvalido
from app.domain.passagem.montagem import ItemDaMontagem, itens_do_json


def duracao_no_video(inicio_seg: float, fim_seg: float) -> float:
    """Quanto a passagem ocupa no vídeo: a duração dela, para cima, até o décimo de segundo.

    Um décimo são 3 quadros, 4800 amostras de som e 100 ms exatos no relógio do MKV: a
    emenda não deixa resto que se some de passagem em passagem. Para cima, para a última
    palavra não sair cortada.
    """
    # Em milissegundos inteiros: 3.3 - 3 dá 0.2999..., e 1.31 - 1 dá 0.3100...
    ms = round(fim_seg * 1000) - round(inicio_seg * 1000)
    return math.ceil(ms / 100) / 10


@dataclass(frozen=True)
class VideoMontado:
    """O que o projeto guarda do roteiro com que foi feito. É cópia: o roteiro pode mudar."""

    tema_id: str
    tema: str
    itens: list[ItemDaMontagem]
    # Ids das passagens de que não se sabe o atraso da webcam: saíram como na live (RN-56).
    sem_correcao: list[str] = field(default_factory=list)

    @property
    def inicios(self) -> list[float]:
        """Em que segundo do vídeo cada passagem começa."""
        duracoes = [duracao_no_video(i.inicio_seg, i.fim_seg) for i in self.itens]
        return [round(t, 1) for t in accumulate(duracoes[:-1], initial=0.0)]

    @property
    def webcam_atrasada(self) -> list[tuple[float, float, int]]:
        """Início, fim e atraso (ms), no tempo do vídeo, das passagens de uma live em que a
        webcam atrasou do começo ao fim: a emenda não corrige isso (RN-56)."""
        return [
            (comeco, comeco + duracao_no_video(i.inicio_seg, i.fim_seg), atraso_ms)
            for i, comeco in zip(self.itens, self.inicios, strict=True)
            if (atraso_ms := (i.sincronia or {}).get("atraso_da_live_ms"))
        ]

    @property
    def duracao_seg(self) -> float:
        return round(sum(duracao_no_video(i.inicio_seg, i.fim_seg) for i in self.itens), 1)

    @property
    def perguntas(self) -> list[tuple[str, float, float]]:
        """Cada pergunta do roteiro, e de que segundo a que segundo do vídeo ela vai (RN-77).

        Vai do começo da passagem dela até a próxima pergunta, que é o capítulo no YouTube:
        passagem sem pergunta segue no anterior. As de antes da primeira pergunta
        entram no dela, porque o YouTube quer o primeiro capítulo em 00:00.
        """
        pares = zip(self.itens, self.inicios, strict=True)
        marcos = [(inicio, item.pergunta) for item, inicio in pares if item.pergunta]
        inicios = [0.0, *(inicio for inicio, _ in marcos[1:])]
        fins = [*inicios[1:], self.duracao_seg]
        return [
            (pergunta, inicio, fim)
            for (_, pergunta), inicio, fim in zip(marcos, inicios, fins, strict=False)
        ]

    def itens_no_trecho(self, inicio_seg: float, fim_seg: float) -> list[ItemDaMontagem]:
        """As passagens que aparecem neste pedaço do vídeo."""
        return [
            item
            for item, comeco in zip(self.itens, self.inicios, strict=True)
            if comeco < fim_seg
            and comeco + duracao_no_video(item.inicio_seg, item.fim_seg) > inicio_seg
        ]

    def e_de(self, tema_id: str, itens: Sequence[ItemDaMontagem]) -> bool:
        """Se este roteiro daria este mesmo vídeo. A pergunta e o papel não mudam a imagem."""
        return self.tema_id == tema_id and [i.pedaco for i in self.itens] == [
            i.pedaco for i in itens
        ]

    def para_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @staticmethod
    def do_json(texto: str) -> VideoMontado:
        campos = json.loads(texto)
        return VideoMontado(**{**campos, "itens": itens_do_json(json.dumps(campos["itens"]))})


def recusar_se_montado(montagem: str | None) -> None:
    """Para o que só vale numa live do YouTube. `montagem` é a coluna do projeto."""
    if montagem is not None:
        raise PedidoInvalido(
            "Este vídeo foi montado com passagens de lives, e isto só vale para uma live do "
            "YouTube. Para mudar o que entra nele, mude o roteiro e gere outro."
        )
