"""A deriva de sincronia de uma camada da live, em degraus (D-1323).

Uma live de react tem duas camadas de vídeo sobre **um** áudio: a webcam de
quem transmite e a tela que ele mostra. Quando o computador do streamer fica
lento, uma camada pode passar a atrasar em relação à voz, e não a outra. A
medida da live do Haddad (D-1309, adendo) mostrou o formato: a webcam fica
sincronizada por 1h30, salta para ~0,7 s de atraso, e volta quase ao normal.
São degraus, não uma reta.

## De onde vem cada número

Para cada janela de 20 s, a infraestrutura entrega a **curva** de correlação
entre o movimento da boca e a variação da voz, em cada atraso de -45 a +45
quadros (o método da D-602; o `MetodoDaMedida` pode alargar o alcance). Uma
janela sozinha é ruído; o empilhamento de ~12 janelas (12 min) separa o pico.
Aqui:

1. empilha blocos deslizantes de janelas e acha o pico de cada um;
2. guarda só os blocos com pico forte (pico/ruído >= o mínimo);
3. toma como **linha de base** o nível mais comum entre os que cabem no viés do
   método (até 200 ms). Sem esse limite, uma câmera atrasada na maior parte da
   live viraria a base, e o trecho bom é que seria "corrigido". O método tem um
   viés constante (a D-602 mediu ~-133 ms) que muda de rosto para rosto, e não
   há régua absoluta. Por isso o que se corrige é o **desvio** em relação ao
   estado normal da própria camada, não o número cru;
4. cada sequência de >= 2 blocos fortes noutro nível, com desvio >= 100 ms,
   vira um degrau. A borda fica na janela em que as curvas passam a favorecer
   o nível novo (D-1330): o bloco tem 12 minutos, e o meio entre dois blocos
   errava por alguns, tempo em que a correção estragaria o que está certo.

## Convenção

`Degrau.atraso_ms > 0`: a imagem da camada está **atrasada** em relação à voz
(a voz chega antes da boca). Para corrigir, a camada deve mostrar no instante
`t` o quadro de `t + atraso`.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass
from statistics import median, pstdev
from typing import Any

FPS = 30
LAG_MAX_QUADROS = 45  # ±1,5 s, o alcance da busca
DURACAO_DA_JANELA_SEG = 20.0

# Medidos na live do Haddad: o degrau real aparece com 3,6 a 6,2x; o começo da
# live, com pouca fala, deu 0,5 a 1,7x. 3,5 separa os dois.
_CONFIANCA_MINIMA = 3.5
_JANELAS_POR_BLOCO = 12
_PASSO_DO_BLOCO = 4
_MEIO_DO_BLOCO = _JANELAS_POR_BLOCO // 2
_SALTO_MINIMO_MS = 100  # 3 quadros: abaixo disso não se percebe nem se distingue do viés
_BLOCOS_MINIMOS = 2
# O viés do método ficou entre -133 e +133 ms nos rostos medidos (D-602 e D-1309).
# Um nível além disto é atraso de verdade, por mais que dure.
_VIES_MAXIMO_MS = 200
# O ruído da curva se mede longe do pico: fora de ±5 quadros (o pico tem ~3 de largura).
_VIZINHANCA_DO_PICO = 5
# Dois blocos estão no mesmo nível se diferem em até um quadro (-800 e -833 ms).
_TOLERANCIA_DE_NIVEL_MS = 1000 / FPS + 1


@dataclass(frozen=True)
class MetodoDaMedida:
    """De quanto em quanto tempo se mede, até onde se procura e que força se exige."""

    espaco_seg: float
    lag_max: int
    confianca_minima: float


METODO_ATUAL = MetodoDaMedida(60.0, LAG_MAX_QUADROS, _CONFIANCA_MINIMA)
# Acha desvio de ~5 min e de até 3 s. Três vezes mais janelas e o dobro de atrasos são mais
# chances de um pico ao acaso: com 3,5 o falso alarme quadruplicava. Com 4,5 fica abaixo do
# atual. Só vira o padrão depois de provado em lives reais.
METODO_DENSO = MetodoDaMedida(20.0, 90, 4.5)


@dataclass(frozen=True)
class JanelaMedida:
    """A curva de uma janela: correlação para cada atraso, com o zero no meio.

    De -45 a +45 quadros, ou mais quando a janela foi medida com um alcance maior.
    Todas as janelas de uma medição têm o mesmo alcance.
    """

    inicio_seg: float
    curva: tuple[float, ...]


@dataclass(frozen=True)
class Degrau:
    """Trecho da live em que a camada está fora do seu estado normal."""

    inicio_seg: float
    fim_seg: float
    atraso_ms: int


@dataclass(frozen=True)
class _Bloco:
    lag_ms: float
    primeira: int  # posição da primeira janela na lista ordenada


def achar_degraus(
    janelas: list[JanelaMedida], confianca_minima: float = _CONFIANCA_MINIMA
) -> list[Degrau]:
    """Os degraus de atraso de uma camada, em ordem. Vazio quando não há o que corrigir."""
    ordenadas = sorted(janelas, key=lambda j: j.inicio_seg)
    blocos = _blocos_fortes(ordenadas, confianca_minima)
    if not blocos:
        return []
    base = _linha_de_base(blocos)
    fim_da_live = ordenadas[-1].inicio_seg + DURACAO_DA_JANELA_SEG
    degraus = []
    for ini, fim in _sequencias_no_mesmo_nivel(blocos):
        nivel = median(b.lag_ms for b in blocos[ini:fim])
        if fim - ini < _BLOCOS_MINIMOS or abs(nivel - base) < _SALTO_MINIMO_MS:
            continue
        inicio = 0.0 if ini == 0 else _localizar_virada(ordenadas, blocos[ini - 1], blocos[ini])
        termino = (
            fim_da_live
            if fim == len(blocos)
            else _localizar_virada(ordenadas, blocos[fim - 1], blocos[fim])
        )
        # lag negativo = voz antes da boca = imagem atrasada = atraso positivo
        degraus.append(Degrau(round(inicio, 1), round(termino, 1), round(base - nivel)))
    return degraus


def deu_para_medir(
    janelas: list[JanelaMedida], confianca_minima: float = _CONFIANCA_MINIMA
) -> bool:
    """Se a camada teve sinal: sem ele, "nenhum degrau" não quer dizer sincronizada."""
    return bool(_blocos_fortes(sorted(janelas, key=lambda j: j.inicio_seg), confianca_minima))


def medir_atraso_normal(
    janelas: list[JanelaMedida], confianca_minima: float = _CONFIANCA_MINIMA
) -> int | None:
    """O atraso da camada no seu estado normal, na convenção do `Degrau`. `None` sem sinal.

    Quase sempre é só o viés do método. Passando dele, a camada esteve atrasada o tempo
    todo: não há trecho bom com que comparar, e por isso nenhum degrau a denuncia.
    """
    blocos = _blocos_fortes(sorted(janelas, key=lambda j: j.inicio_seg), confianca_minima)
    return round(-_linha_de_base(blocos)) if blocos else None


def passa_do_vies(atraso_ms: int | None) -> bool:
    """Se o atraso é grande demais para ser só o viés do método."""
    return atraso_ms is not None and abs(atraso_ms) > _VIES_MAXIMO_MS


def medir_atraso_da_live_inteira(
    janelas: list[JanelaMedida], confianca_minima: float = _CONFIANCA_MINIMA
) -> int:
    """O atraso da camada que nunca esteve certa, na convenção do `Degrau`; 0 se não se sustenta.

    É aproximado: sem trecho bom com que comparar, o viés do método não se desconta. Por
    isso a RN-56 só o corrige a partir de 300 ms (`domain/compartilhado/atraso_da_webcam`).

    Um bloco forte sozinho aparece ao acaso numa live em que a webcam quase não fala. O nível
    precisa da maioria dos blocos fortes e de dois sem janela em comum: vizinhos repetem dois
    terços das janelas, e o ruído de um é o do outro. Em 100 lives simuladas só com ruído, os
    falsos caíram de 37 para 1 (1 h) e de 67 para 4 (2h30), sem perder atraso de verdade.
    """
    blocos = _blocos_fortes(sorted(janelas, key=lambda j: j.inicio_seg), confianca_minima)
    if not blocos:
        return 0
    base = _linha_de_base(blocos)
    no_nivel = [b for b in blocos if abs(b.lag_ms - base) <= _TOLERANCIA_DE_NIVEL_MS]
    maioria = len(no_nivel) * 2 > len(blocos)
    independentes = no_nivel[-1].primeira - no_nivel[0].primeira >= _JANELAS_POR_BLOCO
    atraso_ms = round(-base)
    return atraso_ms if maioria and independentes and passa_do_vies(atraso_ms) else 0


def falta_confirmar_o_atraso(camada: dict[str, Any]) -> bool:
    """Medida de antes de `atraso_da_live_ms` existir que sugere atraso na live inteira."""
    return "atraso_da_live_ms" not in camada and passa_do_vies(camada.get("atraso_normal_ms"))


def listar_instantes_das_janelas(duracao_seg: float, espaco_seg: float = 60.0) -> list[float]:
    """Onde começam as janelas de 20 s: uma por minuto, sem passar do fim."""
    ultimo = duracao_seg - DURACAO_DA_JANELA_SEG
    instantes = []
    t = espaco_seg
    while t <= ultimo:
        instantes.append(t)
        t += espaco_seg
    return instantes


def converter_caixa_em_pixels(
    crop: dict[str, Any], largura: int, altura: int, canvas: tuple[int, int] = (1920, 1080)
) -> tuple[int, int, int, int]:
    """O retângulo do layout (medido no canvas 1920x1080) no quadro do vídeo.

    Arredonda para pares (o ffmpeg recorta melhor assim) e não sai do quadro.
    """
    fx, fy = largura / canvas[0], altura / canvas[1]
    x = max(0, min(largura - 2, round(crop["x"] * fx)))
    y = max(0, min(altura - 2, round(crop["y"] * fy)))
    w = max(2, min(largura - x, round(crop["w"] * fx)))
    h = max(2, min(altura - y, round(crop["h"] * fy)))
    return x // 2 * 2, y // 2 * 2, w // 2 * 2, h // 2 * 2


def obter_atraso_no_instante(degraus: list[Degrau], instante_seg: float) -> int:
    """O atraso a corrigir no instante da live (0 fora de qualquer degrau)."""
    for degrau in degraus:
        if degrau.inicio_seg <= instante_seg < degrau.fim_seg:
            return degrau.atraso_ms
    return 0


def converter_degraus_em_json(degraus: list[Degrau]) -> list[dict[str, Any]]:
    return [asdict(d) for d in degraus]


def ler_degraus(dados: Any) -> list[Degrau]:
    """Lê o que `converter_degraus_em_json` gravou. Ilegível é ausência de degraus."""
    if isinstance(dados, str):
        try:
            dados = json.loads(dados) if dados.strip() else []
        except ValueError:
            return []
    try:
        return [
            Degrau(float(d["inicio_seg"]), float(d["fim_seg"]), int(d["atraso_ms"]))
            for d in dados or []
        ]
    except (KeyError, TypeError, ValueError):
        return []


def _blocos_fortes(
    janelas: list[JanelaMedida], confianca_minima: float = _CONFIANCA_MINIMA
) -> list[_Bloco]:
    blocos = []
    ultimo_inicio = len(janelas) - _JANELAS_POR_BLOCO
    for i in range(0, max(ultimo_inicio, 0) + 1, _PASSO_DO_BLOCO):
        grupo = janelas[i : i + _JANELAS_POR_BLOCO]
        if len(grupo) < _JANELAS_POR_BLOCO:
            break
        lag_ms, forca = _pico(_empilhar([j.curva for j in grupo]))
        if forca >= confianca_minima:
            blocos.append(_Bloco(lag_ms, i))
    return blocos


def _localizar_virada(janelas: list[JanelaMedida], antes: _Bloco, depois: _Bloco) -> float:
    """O início da primeira janela do nível de `depois`.

    Entre os dois blocos, escolhe a divisão em que as janelas da esquerda mais favorecem
    o nível antigo e as da direita mais favorecem o novo. Uma janela sozinha é ruído; a
    soma dos dois lados não é.
    """
    # Pela posição das janelas, e não pelo tempo: quando a câmera some na virada não há
    # janela nenhuma perto do centro dos blocos.
    perto = janelas[antes.primeira + _MEIO_DO_BLOCO - 1 : depois.primeira + _MEIO_DO_BLOCO + 2]
    a_favor_do_antigo = [
        _altura_no_nivel(j.curva, antes.lag_ms) - _altura_no_nivel(j.curva, depois.lag_ms)
        for j in perto
    ]
    melhor = max(
        range(len(perto)),
        key=lambda i: sum(a_favor_do_antigo[:i]) - sum(a_favor_do_antigo[i:]),
    )
    return perto[melhor].inicio_seg


def _altura_no_nivel(curva: tuple[float, ...], lag_ms: float) -> float:
    """A correlação no atraso pedido, com um quadro de folga para cada lado."""
    i = round(lag_ms * FPS / 1000) + len(curva) // 2
    return max(curva[max(0, i - 1) : i + 2])


def _empilhar(curvas: list[tuple[float, ...]]) -> list[float]:
    n = len(curvas)
    return [sum(valores) / n for valores in zip(*curvas, strict=True)]


def _pico(curva: list[float]) -> tuple[float, float]:
    """(atraso em ms, pico/ruído): o ruído é o desvio da curva longe do pico.

    Um atraso pouco além da busca sai com o valor da borda (1600 ms vira 1500), e fica
    assim de propósito: sobram 100 ms, contra 1600 se o bloco fosse descartado.
    """
    i = max(range(len(curva)), key=curva.__getitem__)
    meio = len(curva) // 2
    fora = [v for k, v in enumerate(curva) if abs(k - i) > _VIZINHANCA_DO_PICO]
    ruido = pstdev(fora) if len(fora) > 1 else 0.0
    forca = curva[i] / ruido if ruido > 0 else 0.0
    return (i - meio) * 1000 / FPS, forca


def _linha_de_base(blocos: list[_Bloco]) -> float:
    """O nível mais comum dentro do viés do método; no empate, o que aparece primeiro.

    Sem um nível que se sustente dentro do viés, vale o mais comum de todos: uma
    live atrasada do começo ao fim não tem trecho bom com que se comparar.
    """
    niveis = Counter(_nivel_arredondado(b.lag_ms) for b in blocos)
    plausiveis = {
        nivel: n
        for nivel, n in niveis.items()
        if abs(nivel) <= _VIES_MAXIMO_MS and n >= _BLOCOS_MINIMOS
    }
    candidatos = plausiveis or niveis
    base = max(candidatos, key=candidatos.__getitem__)
    return median(
        b.lag_ms
        for b in blocos
        if abs(_nivel_arredondado(b.lag_ms) - base) < _TOLERANCIA_DE_NIVEL_MS
    )


def _nivel_arredondado(lag_ms: float) -> float:
    """Agrupa níveis vizinhos (-800 e -833) contando em passos de 2 quadros."""
    passo = 2 * 1000 / FPS
    return round(lag_ms / passo) * passo


def _sequencias_no_mesmo_nivel(blocos: list[_Bloco]) -> list[tuple[int, int]]:
    """Intervalos [ini, fim) de blocos consecutivos no mesmo nível."""
    sequencias = []
    ini = 0
    for i in range(1, len(blocos) + 1):
        if i == len(blocos) or abs(blocos[i].lag_ms - blocos[ini].lag_ms) > _TOLERANCIA_DE_NIVEL_MS:
            sequencias.append((ini, i))
            ini = i
    return sequencias
