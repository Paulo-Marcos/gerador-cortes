// RN-88: a sincronia do short, do lado da tela.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, dados, type Schema } from '@/shared/api';
import type { SincroniaDoShort } from './sincroniaDoShort';

export const sincroniaDoShortKey = (shortId: string) => ['shorts', 'sincronia', shortId] as const;

// A medição da live e a conferência do vídeo terminam sem clique nenhum desta tela.
const RELER_MS = 20_000;

export function useSincroniaDoShort(shortId: string | undefined) {
  return useQuery({
    queryKey: sincroniaDoShortKey(shortId ?? ''),
    queryFn: () =>
      dados(api.GET('/api/shorts/{short_id}/sincronia', { params: { path: { short_id: shortId ?? '' } } })),
    enabled: Boolean(shortId),
    refetchInterval: RELER_MS,
  });
}

export function useAjustarSincronia(shortId: string) {
  const cliente = useQueryClient();
  const queryKey = sincroniaDoShortKey(shortId);
  return useMutation({
    mutationKey: queryKey,
    // Uma de cada vez, na ordem dos toques: a mais velha não pode chegar por último.
    scope: { id: queryKey.join('/') },
    mutationFn: (body: Schema<'SincroniaDoShortRequest'>) =>
      dados(api.PUT('/api/shorts/{short_id}/sincronia', { params: { path: { short_id: shortId } }, body })),
    // Na tela na hora: o toque seguinte soma sobre este, e a prévia já muda.
    onMutate: async ({ atraso_ms, alvo = 'webcam' }) => {
      await cliente.cancelQueries({ queryKey });
      const gravado = cliente.getQueryData<SincroniaDoShort>(queryKey);
      cliente.setQueryData<SincroniaDoShort>(queryKey, (antes) =>
        antes && { ...antes, atraso_ms, alvo, modo: atraso_ms === null ? 'automatico' : atraso_ms ? 'manual' : 'como_esta' },
      );
      return gravado;
    },
    onError: (_erro, _pedido, gravado) => cliente.setQueryData(queryKey, gravado),
    onSettled: () => {
      if (cliente.isMutating({ mutationKey: queryKey }) <= 1) void cliente.invalidateQueries({ queryKey });
    },
  });
}

export function useLevarSincronia(shortId: string) {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: () =>
      dados(api.POST('/api/shorts/{short_id}/sincronia/levar', { params: { path: { short_id: shortId } } })),
    onSettled: () => cliente.invalidateQueries({ queryKey: ['shorts', 'sincronia'] }),
  });
}
