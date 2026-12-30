import { useEffect, useRef, type RefObject } from 'react';
import { FATOR_DA_RODA } from './eixoDaOnda';

/** Ctrl + roda sobre a onda amplia a onda, e não a página. */
export function useZoomNaRoda(alvoRef: RefObject<HTMLElement | null>, aoGirar: (fator: number) => void) {
  const atual = useRef(aoGirar);
  atual.current = aoGirar;
  useEffect(() => {
    const alvo = alvoRef.current;
    if (!alvo) return;
    const naRoda = (evento: WheelEvent) => {
      if (!evento.ctrlKey && !evento.metaKey) return;
      evento.preventDefault();
      evento.stopPropagation();
      atual.current(evento.deltaY < 0 ? FATOR_DA_RODA : 1 / FATOR_DA_RODA);
    };
    // `passive: false`: sem o `preventDefault` o navegador dá zoom na página inteira.
    alvo.addEventListener('wheel', naRoda, { passive: false, capture: true });
    return () => alvo.removeEventListener('wheel', naRoda, { capture: true });
  }, [alvoRef]);
}
