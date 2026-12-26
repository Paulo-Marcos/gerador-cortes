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
  return useQueries({
    queries: cortes.map((corte) => ({
      queryKey: metadataKey(corte.id),
      queryFn: () => metadadosApi.obterMetadado(corte.id),
    })),
    combine: porCorte,
  });
}

/**
 * RN-71: as lives que faltam creditar nestes cortes, cada uma uma vez. O metadado que ainda não
 * chegou não deve nada; o que chegou sem a conta devolve `null`, que é "não se sabe".
 */
export function semCreditoNosCortes(metadados: (MetadadoCorte | undefined)[]): string[] | null {
  const lidos = metadados.filter((m) => m !== undefined);
  if (lidos.some((m) => !m.lives_sem_credito)) return null;
  return [...new Set(lidos.flatMap((m) => m.lives_sem_credito ?? []))];
}
