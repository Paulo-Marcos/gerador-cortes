import type WaveSurfer from 'wavesurfer.js';
import { limitar } from '@/lib/limitar';

// O eixo de tempo da onda, o mesmo no editor de corte e na régua dos shorts: a escala do
// zoom, onde um instante cai e quando o vídeo de fato saltou.

/** Zoom 1. A largura desenhada arredonda isto: para achar um pixel, use `medirEixo`. */
export const PX_POR_SEGUNDO = 50;

export const ZOOM_MINIMO = 0.1;
export const ZOOM_MAXIMO = 20;
/** Multiplicativo: somar 1 em 12 é imperceptível, e em 0,1 é um salto de dez vezes. */
export const FATOR_DA_RODA = 1.1;

export const ampliar = (zoom: number, fator: number) => limitar(zoom * fator, ZOOM_MINIMO, ZOOM_MAXIMO);

/** O elemento de dentro do shadow DOM do wavesurfer (`.wrapper`, `.scroll`, `.cursor`). */
export function queryShadow(container: HTMLElement | null, selector: string): HTMLElement | null {
  const host = container?.firstElementChild as HTMLElement | undefined;
  return (host?.shadowRoot?.querySelector(selector) as HTMLElement | null) ?? null;
}

export interface Eixo {
  rolador: HTMLElement;
  pxPorSegundo: number;
}

/**
 * A escala que está na tela, lida da largura desenhada.
 *
 * `50 × zoom` erra: o wavesurfer arredonda a largura e a estica quando a onda cabe na vista.
 * Em sete minutos com zoom 8, a diferença passava de uma tela inteira.
 */
export function medirEixo(container: HTMLElement | null, onda: Pick<WaveSurfer, 'getDuration'> | null): Eixo | null {
  const rolador = queryShadow(container, '.scroll');
  const duracao = onda?.getDuration() ?? 0;
  if (!rolador || duracao <= 0 || rolador.scrollWidth <= 0) return null;
  return { rolador, pxPorSegundo: rolador.scrollWidth / duracao };
}

/** Rola até `segundos` ficar no meio da vista. */
export function centrarEm({ rolador, pxPorSegundo }: Eixo, segundos: number): void {
  rolador.scrollLeft = Math.max(0, segundos * pxPorSegundo - rolador.clientWidth / 2);
}

const RECORTE = '--waveform-progress';

/**
 * Pinta a onda como tocada até `fracao`.
 *
 * São duas camadas: a tocada cresce com a largura, e a outra é recortada por uma variável do
 * wavesurfer. Mexer numa só deixa as duas sobrepostas, ou um pedaço sem onda nenhuma.
 */
export function pintarTocado(container: HTMLElement | null, fracao: number): void {
  const tocado = queryShadow(container, '.progress');
  const porTocar = queryShadow(container, '.canvases');
  const width = `${fracao * 100}%`;
  if (tocado && tocado.style.width !== width) tocado.style.width = width;
  const recorte = String(fracao);
  if (porTocar && porTocar.style.getPropertyValue(RECORTE) !== recorte) porTocar.style.setProperty(RECORTE, recorte);
}

const SALTO_SEG = 0.75;
/** A maior velocidade que os Ajustes aceitam (`normalizarVelocidade`). */
const VELOCIDADE_MAXIMA = 4;

/**
 * O vídeo saltou, ou só tocou enquanto a tela estava ocupada?
 *
 * A 2,5×, 0,3 s sem desenhar já andam 0,75 s de vídeo: medir só a distância toma o vídeo
 * tocando por um salto, e a onda pula. O que ele podia ter tocado nesse tempo não conta;
 * parado, ele não toca nada: passe 0.
 *
 * @example
 * foiSalto(0.9, 0.35) // false — a 2,5× é o que ele toca em 0,35 s
 * foiSalto(5, 0.016)  // true
 * foiSalto(-5, 0.016) // true
 */
export function foiSalto(andouSeg: number, passouSeg: number): boolean {
  if (andouSeg < 0) return andouSeg < -SALTO_SEG;
  return andouSeg > SALTO_SEG + passouSeg * VELOCIDADE_MAXIMA;
}
