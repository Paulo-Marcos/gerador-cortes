// RN-54: as publicações que pararam no meio, lidas do banco e não do lote em memória.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { loteApi } from './loteApi';
import { LOTE_KEY, useLoteAtual } from './useLotePublicacao';

/** Debaixo da chave do lote de propósito: o que relê o lote ("publiquei", cancelar) relê isto. */
export const PENDENCIAS_KEY = [...LOTE_KEY, 'pendencias'] as const;

export function usePendencias() {
  const lote = useLoteAtual().data?.lote;
  return useQuery({
    // Lote novo ou lote que terminou muda quem está pendente: a chave muda junto e relê.
    queryKey: [...PENDENCIAS_KEY, lote?.lote_id ?? '', lote?.terminou ?? true],
    queryFn: () => loteApi.verPendencias(),
    placeholderData: (anterior) => anterior,
  });
}

/** Dispensar ou retomar: a resposta já é a lista mudada, e a tela troca no clique. */
export function useMudarPendencia() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: ({ id, gesto }: { id: string; gesto: 'dispensar' | 'retomar' }) =>
      gesto === 'dispensar' ? loteApi.dispensarPendencia(id) : loteApi.retomarPendencia(id),
    onSuccess: (lista) => cliente.setQueriesData({ queryKey: PENDENCIAS_KEY }, lista),
  });
}
