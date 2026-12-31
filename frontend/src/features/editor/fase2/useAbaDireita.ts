import { useEffect, useState } from 'react';
import type { AbaDireita } from './EditorFase2';

const PEDIDO = 'cutcut:abrir-aba-de-layout';

/** Quem está fora do editor (o parecer da sincronia, no topo da Pós) leva o operador ao layout. */
export const abrirAbaDeLayout = () => window.dispatchEvent(new Event(PEDIDO));

export function useAbaDireita() {
  const estado = useState<AbaDireita>('cenas');
  const [, setAba] = estado;
  useEffect(() => {
    const abrir = () => setAba('layout');
    window.addEventListener(PEDIDO, abrir);
    return () => window.removeEventListener(PEDIDO, abrir);
  }, [setAba]);
  return estado;
}
