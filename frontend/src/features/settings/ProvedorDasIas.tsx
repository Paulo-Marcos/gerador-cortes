import { useMemo, type ReactNode } from 'react';
import { ContextoDasIas } from '@/lib/iaPorEtapa';
import { mapaDasIas, useIasPorEtapa } from './iasPorEtapa';

/** Leva a escolha do canal (RN-89) aos botões de IA de todas as telas. */
export function ProvedorDasIas({ children }: { children: ReactNode }) {
  const etapas = useIasPorEtapa().data?.etapas;
  const mapa = useMemo(() => mapaDasIas(etapas ?? []), [etapas]);
  return <ContextoDasIas.Provider value={mapa}>{children}</ContextoDasIas.Provider>;
}
