"""A referência do público e os blocos de publicação, por canal, no banco (D-908).

O mesmo desenho do `ranking_settings`: o DOMÍNIO
(`domain/publicacao/escalonamento`) é dono das formas, dos padrões e da
validação; aqui mora a camada que resolve o valor do canal (banco ou padrão) e
a fachada de gestão que a tela de Canais consome (descrever, definir, resetar).

Diferença deliberada do ranking: NÃO há seed. Ausência de linha é "segue o
padrão", e o reset apaga a linha — a cascata parcial da RN-10. Assim, um
padrão melhorado numa versão futura chega aos canais que nunca mexeram, em
vez de ficar congelado numa linha semeada no primeiro acesso.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from pathlib import Path

from app.core import channel_paths
from app.domain.publicacao.escalonamento import (
    DESTINOS_ESCALONADOS,
    DIAS_DA_SEMANA,
    PADRAO_DO_PUBLICO,
    PADRAO_POR_DESTINO,
    EscalonamentoInvalido,
    FaixaDoPublico,
    Intensidade,
    ParametrosDoDestino,
    RitmoDaFila,
    sugerir_blocos,
    validar_parametros,
    validar_referencia,
    validar_ritmo_da_fila,
)
from app.infrastructure import escalonamento_store

CHAVE_PUBLICO = "publico"
# RN-84: o controle da fila de um destino é outra linha (`fila:tiktok`), para mexer
# nele não congelar os blocos, nem o contrário.
PREFIXO_DA_FILA = "fila:"

ROTULO_DO_DESTINO = {
    "youtube": "YouTube (vídeos)",
    "youtube_shorts": "YouTube Shorts",
    "tiktok": "TikTok (shorts)",
    "tiktok_horizontal": "TikTok (horizontal)",
    "instagram_reels": "Instagram Reels",
}


def _banco_e_canal(db_path: Path | None, channel_id: str | None) -> tuple[Path, str]:
    db = db_path if db_path is not None else channel_paths.settings_db_path()
    cid = channel_id if channel_id is not None else channel_paths.active_channel_root().name
    return db, cid


# --------------------------------------------------------------------------- #
# Formas de transporte (JSON ↔ dataclasses do domínio)
# --------------------------------------------------------------------------- #


def faixa_para_dict(faixa: FaixaDoPublico) -> dict:
    return {
        "dia": faixa.dia,
        "inicio": faixa.inicio,
        "fim": faixa.fim,
        "intensidade": faixa.intensidade.value,
    }


def dict_para_faixa(dados: dict) -> FaixaDoPublico:
    try:
        return FaixaDoPublico(
            dia=int(dados["dia"]),
            inicio=int(dados["inicio"]),
            fim=int(dados["fim"]),
            intensidade=Intensidade(str(dados["intensidade"])),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise EscalonamentoInvalido(f"faixa do público ilegível: {dados!r}") from exc


def parametros_para_dict(parametros: ParametrosDoDestino) -> dict:
    return {
        "blocos": list(parametros.blocos),
        "itens_por_bloco": parametros.itens_por_bloco,
        "teto_por_dia": parametros.teto_por_dia,
        "intervalo_minimo_min": parametros.intervalo_minimo_min,
        "dias_ativos": sorted(parametros.dias_ativos),
    }


def dict_para_parametros(dados: dict) -> ParametrosDoDestino:
    try:
        return ParametrosDoDestino(
            blocos=tuple(str(b) for b in dados["blocos"]),
            itens_por_bloco=int(dados["itens_por_bloco"]),
            teto_por_dia=int(dados["teto_por_dia"]),
            intervalo_minimo_min=int(dados["intervalo_minimo_min"]),
            dias_ativos=frozenset(int(d) for d in dados["dias_ativos"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise EscalonamentoInvalido(f"parâmetros do destino ilegíveis: {dados!r}") from exc


# --------------------------------------------------------------------------- #
# Resolução (runtime): o que o lote usa
# --------------------------------------------------------------------------- #


def resolver_referencia(
    *, db_path: Path | None = None, channel_id: str | None = None
) -> tuple[FaixaDoPublico, ...]:
    """As faixas do canal ativo — as gravadas, ou o padrão quando ele nunca mexeu."""
    gravada = referencia_gravada(db_path=db_path, channel_id=channel_id)
    return PADRAO_DO_PUBLICO if gravada is None else gravada


def referencia_gravada(
    *, db_path: Path | None = None, channel_id: str | None = None
) -> tuple[FaixaDoPublico, ...] | None:
    """As faixas que o canal gravou, ou `None`: o padrão foi lido em outro canal."""
    db, cid = _banco_e_canal(db_path, channel_id)
    gravado = escalonamento_store.ler(db, cid, CHAVE_PUBLICO)
    if gravado is None:
        return None
    return tuple(dict_para_faixa(f) for f in gravado.get("faixas", []))


def resolver_parametros(
    destino: str, *, db_path: Path | None = None, channel_id: str | None = None
) -> ParametrosDoDestino:
    """Os blocos deste destino no canal ativo — os gravados, ou o padrão."""
    if destino not in PADRAO_POR_DESTINO:
        raise EscalonamentoInvalido(f"destino desconhecido para escalonar: {destino!r}")
    db, cid = _banco_e_canal(db_path, channel_id)
    gravado = escalonamento_store.ler(db, cid, destino)
    parametros = PADRAO_POR_DESTINO[destino] if gravado is None else dict_para_parametros(gravado)
    controle = resolver_controle_da_fila(destino, db_path=db, channel_id=cid)
    return replace(parametros, fila=controle.ritmo if controle.ligado else None)


@dataclass(frozen=True)
class ControleDaFila:
    """O controle da fila de um destino no canal (RN-84): ligado ou não, e os números."""

    ligado: bool
    ritmo: RitmoDaFila

    def como_dict(self) -> dict:
        return {"ligado": self.ligado, **asdict(self.ritmo)}


def _controle_padrao(destino: str) -> ControleDaFila:
    ritmo = PADRAO_POR_DESTINO[destino].fila
    assert ritmo is not None, f"{destino} sem ritmo da fila no padrão"
    return ControleDaFila(True, ritmo)


def _ler_controle(dados: dict) -> ControleDaFila:
    try:
        return ControleDaFila(
            ligado=bool(dados["ligado"]),
            ritmo=RitmoDaFila(
                meta_dias=int(dados["meta_dias"]),
                maximo_por_dia=int(dados["maximo_por_dia"]),
                intervalo_extra_min=int(dados["intervalo_extra_min"]),
            ),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise EscalonamentoInvalido(f"controle da fila ilegível: {dados!r}") from exc


def resolver_controle_da_fila(
    destino: str, *, db_path: Path | None = None, channel_id: str | None = None
) -> ControleDaFila:
    """O padrão, com o que o canal trocou por cima: chave ausente é herança (RN-10)."""
    db, cid = _banco_e_canal(db_path, channel_id)
    gravado = escalonamento_store.ler(db, cid, PREFIXO_DA_FILA + destino) or {}
    return _ler_controle({**_controle_padrao(destino).como_dict(), **gravado})


# --------------------------------------------------------------------------- #
# Fachada de gestão (tela de Canais)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class DestinoDescrito:
    destino: str
    rotulo: str
    parametros: dict
    padrao: dict
    personalizado: bool
    """True quando o canal gravou os próprios blocos; False quando segue o padrão."""
    fila: dict
    fila_padrao: dict


@dataclass(frozen=True)
class EscalonamentoDescrito:
    faixas: list[dict]
    faixas_padrao: list[dict]
    publico_personalizado: bool
    dias_da_semana: tuple[str, ...]
    destinos: list[DestinoDescrito]


def descrever(
    *, db_path: Path | None = None, channel_id: str | None = None
) -> EscalonamentoDescrito:
    """Tudo o que a tela de Canais mostra: o do canal, o padrão e se há diferença."""
    db, cid = _banco_e_canal(db_path, channel_id)
    faixas = resolver_referencia(db_path=db, channel_id=cid)
    return EscalonamentoDescrito(
        faixas=[faixa_para_dict(f) for f in faixas],
        faixas_padrao=[faixa_para_dict(f) for f in PADRAO_DO_PUBLICO],
        publico_personalizado=escalonamento_store.ler(db, cid, CHAVE_PUBLICO) is not None,
        dias_da_semana=DIAS_DA_SEMANA,
        destinos=[
            DestinoDescrito(
                destino=destino,
                rotulo=ROTULO_DO_DESTINO[destino],
                parametros=parametros_para_dict(
                    resolver_parametros(destino, db_path=db, channel_id=cid)
                ),
                padrao=parametros_para_dict(PADRAO_POR_DESTINO[destino]),
                personalizado=escalonamento_store.ler(db, cid, destino) is not None,
                fila=resolver_controle_da_fila(destino, db_path=db, channel_id=cid).como_dict(),
                fila_padrao=_controle_padrao(destino).como_dict(),
            )
            for destino in DESTINOS_ESCALONADOS
        ],
    )


def definir_referencia(
    faixas: list[dict], *, db_path: Path | None = None, channel_id: str | None = None
) -> EscalonamentoDescrito:
    """Grava as faixas do público do canal, validando antes."""
    lidas = [dict_para_faixa(f) for f in faixas]
    validar_referencia(lidas)
    db, cid = _banco_e_canal(db_path, channel_id)
    escalonamento_store.gravar(
        db, cid, CHAVE_PUBLICO, {"faixas": [faixa_para_dict(f) for f in lidas]}
    )
    return descrever(db_path=db, channel_id=cid)


def definir_parametros(
    destino: str, valores: dict, *, db_path: Path | None = None, channel_id: str | None = None
) -> EscalonamentoDescrito:
    """Grava os blocos de um destino, validando contra a grade dele."""
    parametros = dict_para_parametros(valores)
    validar_parametros(parametros, destino)
    db, cid = _banco_e_canal(db_path, channel_id)
    escalonamento_store.gravar(db, cid, destino, parametros_para_dict(parametros))
    return descrever(db_path=db, channel_id=cid)


def definir_controle_da_fila(
    destino: str, valores: dict, *, db_path: Path | None = None, channel_id: str | None = None
) -> EscalonamentoDescrito:
    """Grava só o que difere do padrão: o resto continua herdado (RN-10, RN-84)."""
    if destino not in PADRAO_POR_DESTINO:
        raise EscalonamentoInvalido(f"destino desconhecido para escalonar: {destino!r}")
    controle = _ler_controle(valores)
    validar_ritmo_da_fila(controle.ritmo)
    padrao = _controle_padrao(destino).como_dict()
    trocado = {k: v for k, v in controle.como_dict().items() if v != padrao[k]}
    db, cid = _banco_e_canal(db_path, channel_id)
    if trocado:
        escalonamento_store.gravar(db, cid, PREFIXO_DA_FILA + destino, trocado)
    else:
        escalonamento_store.apagar(db, cid, PREFIXO_DA_FILA + destino)
    return descrever(db_path=db, channel_id=cid)


def resetar(
    chave: str, *, db_path: Path | None = None, channel_id: str | None = None
) -> EscalonamentoDescrito:
    """Volta a chave (`publico`, um destino ou `fila:<destino>`) ao padrão: apaga a linha."""
    if chave != CHAVE_PUBLICO and chave.removeprefix(PREFIXO_DA_FILA) not in PADRAO_POR_DESTINO:
        raise EscalonamentoInvalido(f"não há o que resetar em {chave!r}")
    db, cid = _banco_e_canal(db_path, channel_id)
    escalonamento_store.apagar(db, cid, chave)
    return descrever(db_path=db, channel_id=cid)


def sugerir_blocos_do_canal(
    destino: str, *, db_path: Path | None = None, channel_id: str | None = None
) -> list[str]:
    """Blocos espalhados pela janela forte da referência do canal, para o destino.

    Mantém a quantidade de blocos que o destino já tem: o operador pede "sugira
    pela referência" e recebe as MESMAS N horas, agora alinhadas ao público.
    """
    db, cid = _banco_e_canal(db_path, channel_id)
    parametros = resolver_parametros(destino, db_path=db, channel_id=cid)
    faixas = resolver_referencia(db_path=db, channel_id=cid)
    return list(sugerir_blocos(faixas, len(parametros.blocos), parametros.dias_ativos))
