import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { relerEm, resumoApi, type PedidoDeResumo } from './resumoDaLive';

export const resumoDaLiveKey = (projetoId: string) => ['projeto', projetoId, 'resumo-da-live'] as const;

export function useResumoDaLive(projetoId: string) {
  return useQuery({
    queryKey: resumoDaLiveKey(projetoId),
    queryFn: () => resumoApi.ler(projetoId),
    refetchInterval: (query) => relerEm(query.state.data),
  });
}

export function useMontarResumo(projetoId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (pedido: PedidoDeResumo) => resumoApi.montar(projetoId, pedido),
    // Espera a releitura: sem ela o botão voltaria a valer antes do "Montando o resumo…".
    onSettled: () => qc.invalidateQueries({ queryKey: resumoDaLiveKey(projetoId) }),
  });
}
