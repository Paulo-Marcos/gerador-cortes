import { useRef, useState, type PointerEvent as ReactPointerEvent, type RefObject } from 'react';
import type WaveSurfer from 'wavesurfer.js';

// Arrastar a onda para os lados (fora do modo ponteiro). Saiu do `Waveform` na D-1159,
// sem mudar o comportamento, para a filmstrip caber no teto da catraca de função dele.

/** O elemento de dentro do shadow DOM do wavesurfer (`.wrapper`, `.scroll`, `.cursor`). */
export function queryShadow(container: HTMLElement | null, selector: string): HTMLElement | null {
  const host = container?.firstElementChild as HTMLElement | undefined;
  return (host?.shadowRoot?.querySelector(selector) as HTMLElement | null) ?? null;
}

type OndaRolavel = Partial<Pick<WaveSurfer, 'getScroll' | 'setScroll'>>;

/** Os handlers da camada de arrasto e se ela está sendo arrastada agora. */
export function useArrastoDaOnda(
  ondaRef: RefObject<OndaRolavel | null>,
  containerRef: RefObject<HTMLElement | null>,
) {
  const inicioRef = useRef<{ startX: number; startScroll: number } | null>(null);
  const [arrastando, setArrastando] = useState(false);

  function lerRolagem(): number {
    const onda = ondaRef.current;
    if (onda?.getScroll) return onda.getScroll();
    return queryShadow(containerRef.current, '.scroll')?.scrollLeft ?? 0;
  }

  function escreverRolagem(px: number) {
    const onda = ondaRef.current;
    if (onda?.setScroll) {
      onda.setScroll(Math.max(0, px));
      return;
    }
    const scroller = queryShadow(containerRef.current, '.scroll');
    if (scroller) scroller.scrollLeft = Math.max(0, px);
  }

  function aoApertar(e: ReactPointerEvent<HTMLDivElement>) {
    if (e.button !== 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    inicioRef.current = { startX: e.clientX, startScroll: lerRolagem() };
    setArrastando(true);
  }

  function aoMover(e: ReactPointerEvent<HTMLDivElement>) {
    const inicio = inicioRef.current;
    if (!inicio) return;
    escreverRolagem(inicio.startScroll - (e.clientX - inicio.startX));
  }

  function aoSoltar(e: ReactPointerEvent<HTMLDivElement>) {
    inicioRef.current = null;
    setArrastando(false);
    try {
      e.currentTarget.releasePointerCapture(e.pointerId);
    } catch {
      // ignore
    }
  }

  return { arrastando, aoApertar, aoMover, aoSoltar };
}
