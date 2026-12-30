import { useEffect, type RefObject } from 'react';
import type WaveSurfer from 'wavesurfer.js';
import { useUpgradeTheme } from '@/lib/tema';
import { queryShadow } from '@/shared/onda/eixoDaOnda';
import { desenharContornosDeDentro } from './contornoDeDentro';
import type { ClasseDoTrecho } from './origemDaBorda';
import type { RegionsInstance } from './regioesDaOnda';

// A onda do Bruto diz, pela própria cor, o que acontece com cada pedaço do áudio: fica, sai
// pela IA, sai ajustado por você ou está fora do corte.
//
// Antes ela tinha uma cor só, e o trecho pintava por cima dela: a cor da categoria mais o véu
// deixavam a onda a 1,7:1 do próprio fundo, e nenhuma cor de onda passaria de 3:1 ali. Agora o
// véu e o tom da categoria são o FUNDO do trecho, e a onda passa na frente, na cor do estado.

export type EstadoDaOnda = 'fica' | 'ia' | 'voce' | 'fora';

/** A cor da onda em cada estado. A legenda e o desenho leem daqui, para não divergirem. */
export const TOKEN_DA_ONDA: Record<EstadoDaOnda, string> = {
  fica: '--cc-onda',
  ia: '--cc-onda-sai',
  voce: '--cc-onda-voce',
  fora: '--cc-onda-fora',
};

/** A força do pedaço já tocado: a mesma cor, mais fraca, sem trocar de estado. */
export const FORCA_DO_TOCADO = 0.6;

/** Um pedaço da onda, em segundos do áudio. Em sobreposição, vale o último da lista. */
export type FaixaDaOnda = { estado: EstadoDaOnda; inicio: number; fim: number };

export type RegiaoDaOnda = { id: string; start: number; end: number; element?: Pick<HTMLElement, 'getAttribute'> | null };

/**
 * As faixas saem das regiões DESENHADAS, não da lista de desvios: durante o arrasto de uma
 * borda a lista ainda é a antiga, e a onda precisa trocar de cor junto com o trecho.
 */
export function faixasDaOnda(regioes: readonly RegiaoDaOnda[], duracao: number): FaixaDaOnda[] {
  const faixas: FaixaDaOnda[] = [{ estado: 'fora', inicio: 0, fim: duracao }];
  for (const { id, start: inicio, end: fim, element } of regioes) {
    if (id === 'corte-principal') faixas.push({ estado: 'fica', inicio, fim });
    if (!id.startsWith('desvio-')) continue;
    const classe = element?.getAttribute('data-trecho') as ClasseDoTrecho | null | undefined;
    // O de dentro de outro conta uma vez: a onda fica na cor do trecho que o contém.
    if (classe === 'ia' || classe === 'voce') faixas.push({ estado: classe, inicio, fim });
  }
  return faixas;
}

/**
 * Troca a cor das barras já desenhadas, sem redesenhar a onda. `source-atop` pinta só onde há
 * barra e conserva a transparência dela, então repetir a pintura não muda nada.
 */
export function pintarFaixas(
  canvas: HTMLCanvasElement,
  faixas: readonly FaixaDaOnda[],
  pxPorSegundo: number,
  cores: Record<EstadoDaOnda, string>,
) {
  const ctx = canvas.getContext('2d');
  const largura = Number.parseFloat(canvas.style.width);
  if (!ctx || !(largura > 0)) return;
  const esquerda = Number.parseFloat(canvas.style.left) || 0;
  const escala = canvas.width / largura;
  ctx.globalCompositeOperation = 'source-atop';
  for (const { estado, inicio, fim } of faixas) {
    const de = Math.max(0, (inicio * pxPorSegundo - esquerda) * escala);
    const ate = Math.min(canvas.width, (fim * pxPorSegundo - esquerda) * escala);
    if (ate <= de || !cores[estado]) continue;
    ctx.fillStyle = cores[estado];
    ctx.fillRect(de, 0, ate - de, canvas.height);
  }
  ctx.globalCompositeOperation = 'source-over';
}

/** As cores do tema de agora: o canvas não resolve `var()`. */
function lerCores(): Record<EstadoDaOnda, string> {
  const raiz = getComputedStyle(document.documentElement);
  const ler = (estado: EstadoDaOnda) => raiz.getPropertyValue(TOKEN_DA_ONDA[estado]).trim();
  return { fica: ler('fica'), ia: ler('ia'), voce: ler('voce'), fora: ler('fora') };
}

/**
 * Trecho (1 e 2) < onda (3) < contorno de dentro, alerta e próximo corte (4) < agulha (5). O contêiner das regiões
 * perde o `z-index` para cada região entrar nessa pilha sozinha: preso nele, o trecho ficava
 * na frente da onda. O clique não muda, porque os canvas não recebem ponteiro.
 */
function porAOndaNaFrenteDoVeu(container: HTMLElement) {
  const regioes = queryShadow(container, '[part="regions-container"]');
  if (regioes) regioes.style.zIndex = 'auto';
  for (const seletor of ['.canvases', '.progress']) {
    const camada = queryShadow(container, seletor);
    if (camada && seletor === '.canvases') camada.style.position = 'relative';
    if (camada) camada.style.zIndex = '3';
  }
}

/**
 * Mantém a onda pintada por estado e devolve quem a repinta. O wavesurfer cria canvas novo no
 * zoom, no redimensionar e na rolagem, e as regiões mudam a cada edição: tudo pede pintura, e
 * os pedidos do mesmo instante viram uma só, antes de o navegador mostrar o quadro. Tirar um
 * trecho redesenha todas as regiões (`regioesDaOnda.ts`), e já chega aqui como criação.
 */
export function ligarCoresDaOnda(ws: WaveSurfer, regions: RegionsInstance, container: HTMLElement): () => void {
  let pedida = false;
  const pintar = () => {
    pedida = false;
    const wrapper = queryShadow(container, '.wrapper');
    if (!wrapper) return;
    const duracao = ws.getDuration();
    if (!(duracao > 0)) return;
    const regioes = regions.getRegions();
    const faixas = faixasDaOnda(regioes, duracao);
    const cores = lerCores();
    wrapper.querySelectorAll('canvas').forEach((canvas) => pintarFaixas(canvas, faixas, wrapper.clientWidth / duracao, cores));
    desenharContornosDeDentro(wrapper, regioes, duracao);
  };
  const pedir = () => {
    if (pedida) return;
    pedida = true;
    queueMicrotask(pintar);
  };
  porAOndaNaFrenteDoVeu(container);
  ws.on('redrawcomplete', pedir);
  ws.on('scroll', pedir);
  regions.on('region-created', pedir);
  regions.on('region-update', pedir);
  return pedir;
}

/** Trocar o tema com o editor aberto repinta a onda: o canvas não acompanha o CSS sozinho. */
export function useOndaNoTema(repintarRef: RefObject<(() => void) | null>) {
  const { theme } = useUpgradeTheme();
  useEffect(() => repintarRef.current?.(), [theme, repintarRef]);
}
