"""O que o palco do short desenha: o PNG, a textura e as máscaras de canto.

Saiu do `render_short.py` (D-911), que está no teto de tamanho: o render monta
o quadro; quem decide o que o PALCO põe nele mora aqui.

As máscaras: no estilo limpo toda janela do short tem os cantos arredondados.
O PNG arredonda as janelas que se apoiam no FUNDO; a do insert pousa em cima do
vídeo da pessoa, onde o PNG não alcança. Para essa, o FFmpeg recorta os cantos
com uma máscara (`alphamerge`).
"""

from __future__ import annotations

from pathlib import Path

from app.core import channel_paths
from app.domain.corte.youtube_layout import FUNDO_PADRAO as FUNDO_EDITORIAL_PADRAO
from app.domain.corte.youtube_layout import _normalizar_fundo as textura_valida
from app.domain.short import moldura_short
from app.domain.short.contorno_short import janela_com_contorno, raio_da_janela
from app.domain.short.fundo_short import para_ffmpeg
from app.domain.short.palco_short import PlanoPalco
from app.infrastructure.imagem.mascara_arredondada import mascara_arredondada
from app.infrastructure.render.ffmpeg_short import FUNDO_ECO, Molde
from app.services import palco_componentes, palco_short_png


async def palco_em_png(palco: dict):
    """O PNG do palco deste short, ou `None` para seguir sem ele (D-508).

    O fundo EDITORIAL (a textura) e a cor do fundo são coisas diferentes: a cor
    preenche o que sobra dentro do ffmpeg, e a textura vem no PNG. Enquanto o
    seletor da tela ainda oferece cores da paleta, a textura fica no default do
    canal — trocá-la é a D-509.
    """
    if moldura_short.Moldura(palco["moldura"]) is moldura_short.Moldura.NENHUMA:
        return None

    plano = palco.get("plano")
    if plano is None:
        # D-543: sem plano de palco o render degrada para o recorte 9:16 do
        # quadro cru — mas a MOLDURA nao precisa degradar junto. Aqui a janela e
        # uma so, o que sobra entre as duas faixas, e o palco texturizado serve
        # aos dois caminhos. Sem isto, um corte sem preset saia com duas barras
        # de verde chapado.
        janela = moldura_short.janela_entre_as_faixas(palco["moldura"])
        return await palco_short_png.obter(textura_do_short(palco), [janela] if janela else [])

    janelas = [recorte.janela for recorte in plano.recortes]
    return await palco_short_png.obter(textura_do_short(palco), janelas)


def saiu_sem_palco(plano: object, moldura: list, palco_png: object) -> bool:
    """O gerador do PNG falhou, e o short sai só com as faixas (D-1347).

    Não é falha a moldura desligada (`moldura` vazia), que é escolha do operador, nem o
    corte sem região: ali o render recorta o quadro cru e não usa o PNG, e renderizar de
    novo daria no mesmo.
    """
    return plano is not None and bool(moldura) and palco_png is None


def textura_do_short(palco: dict) -> str:
    """A textura escolhida para este short, ou a padrao do canal (D-552).

    O PNG e a PREVIA leem daqui. Duas fontes para este id fariam a tela e o
    arquivo divergirem sem nada quebrar — que e como a D-549 nasceu.
    """
    # D-554: `or` so pega o vazio. Um id que nao e textura (uma chave de
    # paleta vinda de preset antigo) passaria por aqui e o rasterizador
    # procuraria um fundo inexistente.
    return textura_valida(palco.get("fundo_editorial"), FUNDO_EDITORIAL_PADRAO)


# Espelha `RAIO_DA_JANELA_DO_SHORT` em video-renderer/src/youtube-bg/palco-limpo.tsx.
RAIO_DA_JANELA_DO_SHORT = 24


def fundo_do_quadro(palco: dict) -> str:
    """O que o FFmpeg pinta por baixo das janelas: a cor do canal, ou o eco (D-913).

    O eco só vale com o palco ligado e um plano de janelas: sem palco o short é o
    recorte cru, e sem plano não há janela principal de onde tirar o eco.
    """
    tem_palco = moldura_short.Moldura(palco["moldura"]) is not moldura_short.Moldura.NENHUMA
    if tem_palco and isinstance(palco.get("plano"), PlanoPalco):
        if palco_componentes.ler().eco_no_short:
            return FUNDO_ECO
    return para_ffmpeg(palco["fundo"])


def pasta_das_mascaras() -> Path:
    """O cache das máscaras: regenerável, junto do cache do palco do canal."""
    return channel_paths.palco_cache_dir() / "mascaras"


def moldes_do_short(palco: dict) -> dict[int, Molde]:
    """`{índice do recorte: Molde}`: o que o FFmpeg faz com cada janela além do recorte.

    - Estilo limpo com fundo de palco: só a janela que fica POR CIMA de outra (o
      insert) ganha máscara de canto — as outras, o PNG arredonda.
    - Com eco (D-913): TODA janela é aparada ao seu buraco com contorno e ganha
      os cantos, porque o PNG ficou transparente e não cobre mais a borda.

    Vazio fora do estilo limpo, sem palco (moldura desligada) ou sem plano: o
    short sai como saía, sem passo extra no FFmpeg.
    """
    plano = palco.get("plano")
    if not isinstance(plano, PlanoPalco):
        return {}
    if moldura_short.Moldura(palco["moldura"]) is moldura_short.Moldura.NENHUMA:
        return {}
    componentes = palco_componentes.ler()
    if componentes.estilo != "limpo":
        return {}
    pasta = pasta_das_mascaras()
    if componentes.eco_no_short:
        janelas = [r.janela for r in plano.recortes]
        return {
            indice: _molde_com_contorno(janela, janelas, componentes.contorno_short, pasta)
            for indice, janela in enumerate(janelas)
        }
    return {
        indice: Molde(
            mascara=mascara_arredondada(
                plano.recortes[indice].janela["w"],
                plano.recortes[indice].janela["h"],
                RAIO_DA_JANELA_DO_SHORT,
                pasta,
            )
        )
        for indice in plano.sobrepostos()
    }


def _molde_com_contorno(janela: dict, janelas: list[dict], contorno: int, pasta: Path) -> Molde:
    buraco = janela_com_contorno(janela, janelas, contorno)
    raio = raio_da_janela(buraco)
    mascara = mascara_arredondada(buraco["w"], buraco["h"], raio, pasta) if raio else None
    return Molde(mascara=mascara, buraco=buraco)
