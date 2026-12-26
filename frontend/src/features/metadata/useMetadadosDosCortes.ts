import { useQueries, type UseQueryResult } from '@tanstack/react-query';
import type { MetadadoCorte } from '@/types/models';
import { metadadosApi } from './api/metadados';
import { metadataKey } from './useMetadataCard';

const porCorte = (leituras: UseQueryResult<MetadadoCorte>[]): Record<string, MetadadoCorte> =>
  Object.fromEntries(leituras.flatMap(({ data }) => (data ? [[data.corte_id, data]] : [])));

/**
 * D-1174: o metadado de cada corte da lista. O status de exportação não traz o texto nem o prompt
 * da capa, que fazem o "parcial"; a leitura é a mesma do card, na mesma chave, então o corte aberto
 * não é lido duas vezes e o que ele grava aparece na lista. `porCorte` fica fora do hook: com a
 * função estável o resultado só muda quando um metadado muda, e a casca não é redefinida à toa.
 */
export function useMetadadosDosCortes(cortes: { id: string }[]): Record<string, MetadadoCorte> {
  return useQueries({ queries: cortes.map(leituraDoMetadado), combine: porCorte });
}

const leituraDoMetadado = (corte: { id: string }) => ({
  queryKey: metadataKey(corte.id),
  queryFn: () => metadadosApi.obterMetadado(corte.id),
});

/**
 * RN-71: as lives que faltam creditar nestes cortes, cada uma uma vez. O metadado que ainda não
 * chegou não deve nada; o que falhou, ou chegou sem a conta, dá `null`, que é "não se sabe".
 */
export function useLivesSemCredito(cortes: { id: string }[]): string[] | null {
  return useQueries({ queries: cortes.map(leituraDoMetadado), combine: semCreditoNasLeituras });
}

export function semCreditoNasLeituras(
  leituras: Pick<UseQueryResult<MetadadoCorte>, 'data' | 'isError'>[],
): string[] | null {
  if (leituras.some(({ data, isError }) => (data ? !data.lives_sem_credito : isError))) return null;
  return [...new Set(leituras.flatMap(({ data }) => data?.lives_sem_credito ?? []))];
}
