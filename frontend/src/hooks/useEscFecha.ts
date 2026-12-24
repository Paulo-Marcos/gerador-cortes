import { useEffect, type RefObject } from 'react';
import { useFuncaoEstavel } from './useFuncaoEstavel';

/**
 * Enquanto `aberto`, o Esc é deste painel: fecha-o e não segue adiante. Na captura, porque
 * deixá-lo passar sairia também do modo foco ou fecharia o que estiver atrás. O foco volta a
 * `gatilho`, o botão que abriu: o item focado some junto com o painel.
 */
export function useEscFecha(
  aberto: boolean,
  fechar: () => void,
  gatilho: RefObject<HTMLElement | null>,
) {
  const aoFechar = useFuncaoEstavel(fechar);
  useEffect(() => {
    if (!aberto) return;
    const aoTeclar = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      e.stopPropagation();
      aoFechar();
      gatilho.current?.focus();
    };
    document.addEventListener('keydown', aoTeclar, true);
    return () => document.removeEventListener('keydown', aoTeclar, true);
  }, [aberto, aoFechar, gatilho]);
}
