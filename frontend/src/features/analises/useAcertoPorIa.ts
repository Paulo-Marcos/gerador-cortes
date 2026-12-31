import { useQuery } from '@tanstack/react-query';
import { analisesApi, type AcertoPorIa } from './api';

export const ACERTO_POR_IA_KEY = ['analises', 'acerto-por-ia'] as const;

/** Quanto cada IA acerta nos motivos da nota do bruto (RN-92). */
export function useAcertoPorIa() {
  return useQuery<AcertoPorIa>({
    queryKey: ACERTO_POR_IA_KEY,
    queryFn: () => analisesApi.acertoPorIa(),
    staleTime: 15_000,
  });
}
