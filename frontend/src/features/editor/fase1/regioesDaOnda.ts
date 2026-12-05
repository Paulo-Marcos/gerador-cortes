import type RegionsPlugin from 'wavesurfer.js/dist/plugins/regions.esm.js';
import type { AlertaConferir, Desvio } from '@/types/models';
import { corDoSegmento } from './trechoBadge';
import { marcarSobAgulha } from './agulhaDaOnda';
import { hmsParaSeg } from '../timeUtils';
import { classificarTrechos, ESTILO_DO_TRECHO, ROTULO_DO_TRECHO, type ClasseDoTrecho } from './origemDaBorda';

// As regiões pintadas na onda da timeline: o corte, os trechos a remover e os
// alertas para conferir (D-998). Saiu do TimelinePanel, que está no teto da
// catraca de tamanho (D-771).

export type RegionsInstance = ReturnType<typeof RegionsPlugin.create>;

function elementoDa(region: unknown): HTMLElement | undefined {
  return (region as { element?: HTMLElement }).element;
}

export function drawRegions(
  regions: RegionsInstance,
  inicioSeg: number,
  fimSeg: number,
  desvios: Desvio[],
  offset: number,
  locked: boolean,
  alertas: AlertaConferir[],
  corDoCorte: string,
  /** D-1150: o trecho sob a agulha (-1 = nenhum). As regiões nascem de novo a cada
   *  redesenho; sem isto o contorno de aviso sumia até a agulha mudar de trecho. */
  sobAgulha = -1,
) {
  regions.clearRegions();
  const canMove = !locked;
  const mainRegion = regions.addRegion({
    id: 'corte-principal',
    start: Math.max(0, inicioSeg - offset),
    end: Math.max(0.1, fimSeg - offset),
    color: corDoCorte,
    drag: false,
    resize: false,
  });
  const regionEl = elementoDa(mainRegion);
  if (regionEl) {
    regionEl.style.overflow = 'visible';
    regionEl.style.pointerEvents = 'none';
  }
  const classes = classificarTrechos(desvios);
  const trechos: { id: string; element?: HTMLElement | null }[] = [];
  desvios.forEach((d, idx) => {
    try {
      const start = hmsParaSeg(d.inicio_hms) - offset;
      const end = hmsParaSeg(d.fim_hms) - offset;
      if (end <= start) return;
      // D-515: a cor vem da CATEGORIA, e da mesma fonte que pinta o badge do
      // card. Antes era um vermelho unico cravado aqui: vinte trechos, vinte
      // barras iguais, e a unica forma de saber qual era qual era clicar.
      const region = regions.addRegion({
        id: `desvio-${idx}`,
        start: Math.max(0, start),
        end: Math.max(0.1, end),
        color: corDoSegmento(d),
        drag: canMove,
        resize: canMove,
      });
      const el = elementoDa(region);
      trechos.push({ id: `desvio-${idx}`, element: el });
      if (el) marcarOrigem(el, classes[idx]);
      // Travado, o trecho não tem alças: não há fio a tirar.
      if (!canMove && el) el.style.pointerEvents = 'none';
      else if (el) tirarFioDasAlcas(el);
    } catch {
      // skip malformed desvio
    }
  });
  // As regiões nascem limpas: só há o que marcar com a agulha num trecho.
  if (sobAgulha >= 0) marcarSobAgulha(trechos, sobAgulha);
  alertas.filter((a) => !a.conferido).forEach((a) => desenharAlerta(regions, a, offset));
}

/** D-1091: a borda diz de quem é o trecho (IA ou você); o de dentro de outro é uma faixa. */
function marcarOrigem(el: HTMLElement, classe: ClasseDoTrecho) {
  el.setAttribute('data-trecho', classe);
  el.title = ROTULO_DO_TRECHO[classe];
  Object.assign(el.style, ESTILO_DO_TRECHO[classe]);
}

/**
 * D-1272: as alças de arrastar do wavesurfer nascem com um fio preto de 2 px
 * (`borderLeft`/`borderRight` em `regions.esm.js`), que somava à borda do trecho e
 * tapava a onda justo na beirada. A alça continua (6 px de pegar, o cursor de
 * redimensionar); só o fio sai, e o limite fica sendo a borda de 1 px do trecho.
 */
export function tirarFioDasAlcas(el: HTMLElement) {
  el.querySelectorAll<HTMLElement>('[part~="region-handle"]').forEach((alca) => {
    alca.style.borderLeft = 'none';
    alca.style.borderRight = 'none';
  });
}

/**
 * D-998: o alerta é uma faixa no TOPO da onda, não um bloco cheio. Bloco cheio
 * é trecho que sai; a faixa marca um trecho que fica e pede checagem de fato.
 * Não captura o clique: clicar ali posiciona o player, como no resto da onda.
 */
function desenharAlerta(regions: RegionsInstance, alerta: AlertaConferir, offset: number) {
  const region = regions.addRegion({
    id: `alerta-${alerta.id}`,
    start: Math.max(0, alerta.inicio_seg - offset),
    end: Math.max(0.1, alerta.fim_seg - offset),
    color: 'transparent',
    drag: false,
    resize: false,
  });
  const el = elementoDa(region);
  if (!el) return;
  el.setAttribute('data-alerta-conferir', alerta.id);
  el.title = `Conferir: ${alerta.motivo}`;
  el.style.cssText += [
    ';pointer-events:none',
    'height:14px',
    'border-top:3px solid var(--cc-aviso)',
    'background:repeating-linear-gradient(135deg, color-mix(in oklab, var(--cc-aviso) 35%, transparent) 0 4px, transparent 4px 8px)',
    'z-index:4',
  ].join(';');
}
