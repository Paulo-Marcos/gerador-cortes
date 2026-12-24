import { useEffect, useState } from 'react';

/**
 * Relógio próprio: o poll só re-renderiza quando algo muda, e é justamente no
 * job travado — que não muda — que o operador precisa ver o tempo correndo.
 */
export function useRelogio(ligado = true): number {
  const [agora, setAgora] = useState(() => Date.now());
  useEffect(() => {
    if (!ligado) return;
    const timer = window.setInterval(() => setAgora(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [ligado]);
  return agora;
}
