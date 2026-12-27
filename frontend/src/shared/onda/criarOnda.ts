import WaveSurfer from 'wavesurfer.js';
import { criarRegioes } from './criarRegioes';
import { PX_POR_SEGUNDO } from './eixoDaOnda';

interface Aparencia {
  zoom: number;
  altura: number | 'auto';
  cor: string;
  corTocada: string;
  corDaAgulha: string;
}

/** A onda das duas telas: as mesmas barras e a mesma escala, muda e sem rolar por conta própria. */
export function criarOnda(container: HTMLElement, { zoom, altura, cor, corTocada, corDaAgulha }: Aparencia) {
  const regioes = criarRegioes();
  const onda = WaveSurfer.create({
    container,
    waveColor: cor,
    progressColor: corTocada,
    cursorColor: corDaAgulha,
    cursorWidth: 2,
    barWidth: 1.5,
    barGap: 0.6,
    height: altura,
    // Quem rola é o `useAgulhaDaOnda`.
    autoCenter: false,
    autoScroll: false,
    minPxPerSec: PX_POR_SEGUNDO * zoom,
  });
  onda.registerPlugin(regioes);
  // Quem toca é o <video> ao lado: dois sons do mesmo arquivo sairiam em eco.
  onda.setVolume(0);
  return { onda, regioes };
}
