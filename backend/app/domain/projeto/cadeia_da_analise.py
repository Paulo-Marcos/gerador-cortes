"""RN-61: a live baixada segue sozinha até os trechos: as análises e os trechos.

Aqui mora o que a live guarda sobre a cadeia: o pedido (quais IAs), o que falta e o
que falhou, com o motivo. Não é um segundo status: o ciclo da live continua sendo o do
`ciclo_projeto`, e quais cortes precisam de trechos se lê dos próprios cortes. O que
se guarda é só o que o banco não diz de outro jeito: que esta live PEDIU a cadeia (a
antiga, parada em `pronto`, não pediu) e que IA ainda não respondeu.

Puro: sem banco e sem I/O.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, replace
from typing import Literal, get_args

from app.domain.compartilhado.ia_por_etapa import IAS
from app.domain.compartilhado.provider_ia import ProviderIA

# Em fila, não em paralelo: a segunda precisa ver os cortes da primeira para juntar os
# que se sobrepõem (RN-53).
IAS_DA_CADEIA = IAS
TRECHOS = "trechos"
# RN-75: fora das `etapas` que a tela lista, porque a falha dele não deixa a análise incompleta.
ASSUNTOS = "assuntos"
Situacao = Literal["pendente", "rodando", "feita", "falhou"]
INTERROMPIDA = "Interrompida antes do fim, pela Fila."
NOME_DA_IA: dict[str, str] = {"claude": "Claude", "gemini": "Gemini"}


@dataclass(frozen=True)
class CorteDaCadeia:
    """O que a cadeia lê de um corte. As bordas e os modelos são os da PROPOSTA (o
    snapshot), que só a junção das análises muda; o ajuste do operador não conta."""

    id: str
    modelos: tuple[str, ...]
    inicio_seg: float
    fim_seg: float
    geracoes_de_trechos: int

    def veio_da(self, ia: ProviderIA) -> bool:
        return ia in self.modelos


@dataclass(frozen=True)
class PlanoDaCadeia:
    """RN-89: as IAs que o canal tinha escolhido quando a live pediu a cadeia. Fica gravado
    nela: mudar a configuração vale para a próxima live, e a que está em andamento termina
    com o que começou. O padrão é o de fábrica, o da cadeia gravada antes da escolha."""

    analise: tuple[ProviderIA, ...] = IAS_DA_CADEIA
    # None: os trechos de cada corte são da IA que o propôs.
    trechos: ProviderIA | None = None
    # A segunda só entra se a primeira falhar (RN-75).
    assuntos: tuple[ProviderIA, ...] = IAS_DA_CADEIA


@dataclass
class Cadeia:
    faltam: list[ProviderIA] = field(default_factory=lambda: list(IAS_DA_CADEIA))
    falta_trechos: bool = True
    # RN-75: o mapa de assuntos. Só a live nova o pede; a cadeia gravada antes, não.
    faltam_assuntos: bool = False
    # Por etapa ("claude", "gemini", "trechos", "assuntos"): por que parou. Quem está aqui
    # só volta a rodar com o "Repetir" do operador.
    falhas: dict[str, str] = field(default_factory=dict)
    # Os cortes que não pedem trechos: os que já existiam quando a cadeia começou e os que
    # ela já atendeu, com as bordas e a contagem de então. None: a cadeia não começou.
    resolvidos: dict[str, list[float]] | None = None
    usar_diarizacao: bool = True
    plano: PlanoDaCadeia = PlanoDaCadeia()

    @property
    def a_analisar(self) -> list[ProviderIA]:
        return [ia for ia in self.faltam if ia not in self.falhas]

    @property
    def aberta(self) -> bool:
        """Ainda há o que rodar sem o operador pedir?"""
        return (
            bool(self.a_analisar)
            or (self.falta_trechos and TRECHOS not in self.falhas)
            or self.vai_separar_assuntos
        )

    @property
    def incompleta(self) -> bool:
        """Falta algo que o "Repetir" deva oferecer? O mapa que o operador mandou parar não
        conta sozinho: quem o oferece é o editor (RN-75)."""
        parado = self.falhas.get(ASSUNTOS) == INTERROMPIDA
        return self.aberta or bool(self.falhas.keys() - ({ASSUNTOS} if parado else set()))

    @property
    def vai_separar_assuntos(self) -> bool:
        return self.faltam_assuntos and ASSUNTOS not in self.falhas

    @property
    def outras_a_fazer(self) -> list[str]:
        """O que ainda falta além das análises."""
        trechos = [TRECHOS] if self.falta_trechos else []
        return [*trechos, *([ASSUNTOS] if self.faltam_assuntos else [])]

    @property
    def ias_dos_assuntos(self) -> list[ProviderIA]:
        """Na ordem do plano, sem a que já falhou na análise."""
        return [ia for ia in self.plano.assuntos if ia not in self.falhas]

    def situacao_dos_assuntos(self, *, rodando: bool) -> Situacao | None:
        """None: nada a dizer, porque o mapa já saiu ou a live não o pediu."""
        if not self.faltam_assuntos:
            return None
        if rodando:
            return "rodando"
        return "falhou" if ASSUNTOS in self.falhas else "pendente"

    def concluir_assuntos(self) -> None:
        self.faltam_assuntos = False
        self.falhas.pop(ASSUNTOS, None)

    def situacao(self, etapa: str, *, rodando: bool) -> Situacao:
        if rodando:
            return "rodando"
        if etapa in self.falhas:
            return "falhou"
        # Sem nenhuma análise não há corte: a etapa dos trechos não chegou a acontecer.
        sem_cortes = len(self.faltam) == len(self.plano.analise)
        falta = self.falta_trechos or sem_cortes if etapa == TRECHOS else etapa in self.faltam
        return "pendente" if falta else "feita"

    def concluir(self, ia: ProviderIA) -> None:
        self.faltam = [f for f in self.faltam if f != ia]
        self.falhas.pop(ia, None)

    def trocar(self, de: ProviderIA, para: ProviderIA) -> None:
        """RN-90: `para` fez a análise no lugar de `de`, a única do plano."""
        self.plano = replace(self.plano, analise=(para,))
        self.concluir(de)

    def falhar(self, etapa: str, motivo: str) -> None:
        self.falhas[etapa] = motivo

    def conferir_os_trechos(self, sem_trechos: int) -> None:
        """O que a falha dos trechos ainda vale agora: o operador pode ter gerado, por fora
        da cadeia, os de alguns cortes ou os de todos. Cancelada antes de começar, a cadeia
        não sabe quais cortes são dela, e não cobra os antigos."""
        if TRECHOS not in self.falhas:
            return
        if not sem_trechos:
            del self.falhas[TRECHOS]
            self.falta_trechos = False
            return
        if self.resolvidos is None:
            return
        quantos = "1 corte ficou" if sem_trechos == 1 else f"{sem_trechos} cortes ficaram"
        self.falhas[TRECHOS] = f"{quantos} sem trechos. {self.falhas[TRECHOS]}"

    def repetir(self) -> None:
        """Libera só o que falhou: a IA que já respondeu não roda de novo."""
        self.falhas = {}
        self.falta_trechos = True

    def comecar(self, cortes: Iterable[CorteDaCadeia]) -> None:
        """Os cortes de antes da cadeia não são tocados (D-976). Na retomada, não refaz a foto."""
        if self.resolvidos is None:
            self.resolvidos = {}
            for corte in cortes:
                self.resolver(corte)

    def resolver(self, corte: CorteDaCadeia) -> None:
        resolvidos = self.resolvidos if self.resolvidos is not None else {}
        resolvidos[corte.id] = [corte.inicio_seg, corte.fim_seg, corte.geracoes_de_trechos]
        self.resolvidos = resolvidos

    def pede_trechos(self, corte: CorteDaCadeia) -> bool:
        """O corte da IA que nasceu na cadeia, ou que a junção alargou, e ainda não teve
        rodada de trechos. Uma rodada pedida à mão no meio do caminho também conta."""
        if not any(corte.veio_da(ia) for ia in IAS_DA_CADEIA):
            return False
        antes = (self.resolvidos or {}).get(corte.id)
        if antes is None:
            return corte.geracoes_de_trechos == 0
        inicio, fim, geracoes = antes
        return (corte.inicio_seg, corte.fim_seg) != (inicio, fim) and (
            corte.geracoes_de_trechos <= geracoes
        )

    def ia_dos_trechos(self, corte: CorteDaCadeia) -> ProviderIA:
        """A do plano; sem ela, quem propôs o corte e, no corte das duas, a que não falhou."""
        if self.plano.trechos is not None:
            return self.plano.trechos
        propuseram: list[ProviderIA] = [ia for ia in IAS_DA_CADEIA if corte.veio_da(ia)]
        sem_falha: list[ProviderIA] = [ia for ia in propuseram if ia not in self.falhas]
        return (sem_falha or propuseram)[0]

    def motivo_das_falhas(self) -> str:
        """As falhas das IAs numa frase; o mesmo motivo nas duas aparece uma vez só."""
        motivos = {ia: self.falhas[ia] for ia in IAS_DA_CADEIA if ia in self.falhas}
        if len(set(motivos.values())) == 1:
            return next(iter(motivos.values()))
        return " ".join(f"{NOME_DA_IA[ia]}: {motivo}" for ia, motivo in motivos.items())


def nova_cadeia(plano: PlanoDaCadeia, *, usar_diarizacao: bool = True) -> Cadeia:
    return Cadeia(faltam=list(plano.analise), usar_diarizacao=usar_diarizacao, plano=plano)


def pedir_de_novo(
    anterior: Cadeia | None,
    *,
    usar_diarizacao: bool = True,
    plano: PlanoDaCadeia = PlanoDaCadeia(),
) -> Cadeia:
    """A análise outra vez. O corte que ficou sem trechos na rodada anterior segue devendo."""
    nova = nova_cadeia(plano, usar_diarizacao=usar_diarizacao)
    nova.faltam_assuntos = anterior is not None and anterior.faltam_assuntos
    if anterior is not None and anterior.falta_trechos:
        nova.resolvidos = anterior.resolvidos
    return nova


def retomar(anterior: Cadeia | None, plano: PlanoDaCadeia = PlanoDaCadeia()) -> Cadeia:
    """O "Reiniciar" da live em erro: só o que faltou, ou a cadeia inteira se nada faltava."""
    if anterior is None or not anterior.faltam:
        return pedir_de_novo(anterior, plano=plano)
    anterior.repetir()
    return anterior


def gravar(cadeia: Cadeia) -> str:
    return json.dumps(asdict(cadeia), ensure_ascii=False)


def ler(texto: str | None) -> Cadeia | None:
    """A cadeia da live, ou None na live que não a pediu (as de antes da regra)."""
    if not texto:
        return None
    dados = json.loads(texto)
    conhecidas = get_args(ProviderIA)
    return Cadeia(
        faltam=[ia for ia in dados.get("faltam", []) if ia in conhecidas],
        falta_trechos=bool(dados.get("falta_trechos")),
        faltam_assuntos=bool(dados.get("faltam_assuntos")),
        falhas=dict(dados.get("falhas") or {}),
        resolvidos=dados.get("resolvidos"),
        usar_diarizacao=bool(dados.get("usar_diarizacao", True)),
        plano=_ler_o_plano(dados.get("plano")),
    )


def _ler_o_plano(dados: dict | None) -> PlanoDaCadeia:
    """Sem plano, a cadeia é de antes da escolha: vale o de fábrica, com que ela começou."""
    if not dados:
        return PlanoDaCadeia()
    return PlanoDaCadeia(
        analise=tuple(dados["analise"]),
        trechos=dados["trechos"],
        assuntos=tuple(dados["assuntos"]),
    )
