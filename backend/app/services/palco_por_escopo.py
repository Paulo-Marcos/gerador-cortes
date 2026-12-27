"""O palco de um projeto ou de um corte, por tipo de vídeo (D-923).

O palco global é o do canal (tela de Canais). No modal de posição do pós (o
horizontal) e no do short, o operador ajusta o palco só do corte ou do projeto;
a regra da cascata mora em `domain/canal/palco_do_escopo.py`.

Guarda: a mesma tabela dos componentes do canal (`palco_componentes_store`),
numa linha por escopo (`escopo:projeto:<id>`, `escopo:corte:<id>`), com uma
escolha por tipo (`{"horizontal": {...}, "short": {...}}`). O banco já é por
canal, então a chave não precisa dizer o canal.

Render: `fixar_para_render` põe as escolhas do corte no contexto do render em
curso (`channel_paths.PALCO_DO_CORTE_NO_RENDER`). Daí em diante quem lê os
componentes (`palco_componentes.ler`) vê o palco do corte, e o cache do PNG do
palco vai para a pasta daquela escolha. As marcas do corte (Fire, Leitura) vão
junto: são elas que dão a cor do palco limpo (RN-79).

`herdado` é o palco do preset que o corte do short herda da live ou do canal
(RN-81, `palco_padrao.componentes_herdados`): entra na leitura, nunca na gravação.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.core import channel_paths
from app.domain.canal import palco_do_escopo
from app.domain.canal.palco_componentes import PalcoComponentes, mesclar
from app.domain.canal.palco_do_escopo import PalcoHerdado
from app.domain.corte.marcas_do_corte import SEM_MARCAS, marcas_para_renderer
from app.services import escolha_do_palco, palco_componentes, palco_padrao, youtube_palco


def _acima(
    escopo: str,
    projeto_id: str | None,
    tipo: str,
    herdado: PalcoHerdado | None,
    db_path: Path | None,
) -> PalcoComponentes:
    """O palco do nível de cima: o canal, e o que o corte herda quando o escopo é ele."""
    canal = palco_componentes.ler_do_canal(db_path=db_path)
    if escopo == "projeto":
        return canal
    do_projeto = escolha_do_palco.ler("projeto", projeto_id, tipo, db_path=db_path)
    return palco_do_escopo.aplicar(canal, *palco_do_escopo.degraus(do_projeto, {}, herdado))


def gravar_escolha(
    escopo: str,
    alvo_id: str,
    tipo: str,
    componentes: dict[str, Any] | None,
    *,
    projeto_id: str | None = None,
    herdado: PalcoHerdado | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Grava o palco do escopo: só o que difere do nível de cima. `None` volta a herdar."""
    acima = _acima(escopo, projeto_id, tipo, herdado, db_path)
    escolha = (
        palco_do_escopo.diferenca(acima.para_dict(), mesclar(acima, componentes).para_dict())
        if componentes
        else {}
    )
    escolha_do_palco.gravar(escopo, alvo_id, tipo, escolha, db_path=db_path)
    return escolha


def resolver(
    projeto_id: str | None,
    corte_id: str | None,
    tipo: str,
    *,
    herdado: PalcoHerdado | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """O palco que vale para o corte no tipo, de onde ele vem e o que cada nível escolheu."""
    do_projeto = escolha_do_palco.ler("projeto", projeto_id, tipo, db_path=db_path)
    do_corte = escolha_do_palco.ler("corte", corte_id, tipo, db_path=db_path)
    canal = palco_componentes.ler_do_canal(db_path=db_path)
    return {
        "tipo": tipo,
        "origem": palco_do_escopo.origem(do_projeto, do_corte, herdado),
        "efetivo": palco_do_escopo.aplicar(
            canal, *palco_do_escopo.degraus(do_projeto, do_corte, herdado)
        ),
        "projeto": do_projeto,
        "corte": do_corte,
    }


async def consultar(
    projeto_id: str, corte_id: str | None, tipo: str, *, com_heranca: bool
) -> dict[str, Any]:
    """`resolver` para a tela, contando ou não o preset que os shorts do corte herdam (RN-81)."""
    herdado = await palco_padrao.herdado_no_tipo(corte_id, tipo) if com_heranca else None
    return resolver(projeto_id, corte_id, tipo, herdado=herdado)


async def gravar_com_heranca(
    escopo: str,
    projeto_id: str,
    corte_id: str | None,
    tipo: str,
    componentes: dict[str, Any] | None,
) -> dict[str, Any]:
    """`gravar_escolha` contando o preset herdado: só o que difere dele fica no corte.

    Devolve o palco que passa a valer.
    """
    alvo = projeto_id if escopo == "projeto" else corte_id or ""
    herdado = await palco_padrao.herdado_no_tipo(corte_id, tipo)
    gravar_escolha(escopo, alvo, tipo, componentes, projeto_id=projeto_id, herdado=herdado)
    return resolver(projeto_id, corte_id, tipo, herdado=herdado)


def fixar_para_render(
    projeto_id: str | None,
    corte_id: str | None,
    tipo: str,
    *,
    marcas: dict[str, bool] = SEM_MARCAS,
    herdado: PalcoHerdado | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Põe as escolhas do corte (sobre as do projeto) e as marcas dele no contexto do render.

    Sempre fixa, mesmo vazio: um worker que renderiza um corte depois do outro
    na mesma tarefa não pode herdar o palco do corte anterior.
    """
    escolhas = palco_do_escopo.degraus(
        escolha_do_palco.ler("projeto", projeto_id, tipo, db_path=db_path),
        escolha_do_palco.ler("corte", corte_id, tipo, db_path=db_path),
        herdado,
    )
    channel_paths.PALCO_DO_CORTE_NO_RENDER.set(
        json.dumps(escolhas, sort_keys=True) if escolhas else ""
    )
    # Só o limpo usa as marcas: no estilo atual elas só separariam PNGs iguais.
    limpo = palco_componentes.ler(db_path=db_path).estilo == "limpo"
    channel_paths.MARCAS_DO_CORTE_NO_RENDER.set(json.dumps(marcas, sort_keys=True) if limpo else "")
    return escolhas


def fixar_do_corte(
    projeto_id: str | None, corte: Any, tipo: str, herdado: PalcoHerdado | None = None
) -> None:
    """Fixa o palco e as marcas de um corte para o render dele (RN-79)."""
    marcas = marcas_para_renderer(
        getattr(corte, "is_fire", False), getattr(corte, "is_leitura", False)
    )
    fixar_para_render(projeto_id, corte.id, tipo, marcas=marcas, herdado=herdado)


async def pre_gerar_do_projeto(projeto_id: str, layout_youtube: str | dict) -> Path | None:
    """O PNG do palco do layout padrão do projeto, onde o render de um corte normal o procura.

    Roda em tarefa própria: o que fixa no contexto não vaza para quem a disparou.
    """
    fixar_para_render(projeto_id, None, "horizontal")
    return await youtube_palco.ensure_palco_png(layout_youtube)


async def resolver_palco_do_short(
    short_id: str, corte: Any, herdado: PalcoHerdado | None = None
) -> dict:
    """O plano de palco do short, já com o palco do corte (D-923) ou o que ele herda (RN-81)."""
    from app.services import palco_shorts

    fixar_do_corte(corte.projeto_id, corte, "short", herdado)
    return await palco_shorts.resolver_para_render(short_id)
