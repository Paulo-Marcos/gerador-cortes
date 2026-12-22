import { type QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { filaDeIaApi, type SuspensaoDaIa } from './api';

export const SUSPENSOES_KEY = ['fila-de-ia', 'suspensoes'] as const;

// O lote falha em segundo plano, sem gesto que avise a tela: só perguntando se descobre.
const POLL_MS = 5_000;

export function useSuspensoesDaIa(): SuspensaoDaIa[] {
  const { data } = useQuery({
    queryKey: SUSPENSOES_KEY,
    queryFn: filaDeIaApi.suspensoes,
    refetchInterval: POLL_MS,
    refetchOnWindowFocus: true,
    // Backend fora do ar tem o próprio sintoma; insistir encheria o console.
    retry: false,
  });
  return data?.suspensoes ?? [];
}

/** Pede o "Retomar" e guarda o que o backend diz que segue suspenso: o aviso some na hora. */
export function mutacaoDeRetomar(cliente: QueryClient) {
  return {
    mutationFn: filaDeIaApi.retomar,
    onSuccess: (estado: Awaited<ReturnType<typeof filaDeIaApi.retomar>>) =>
      cliente.setQueryData(SUSPENSOES_KEY, estado),
  };
}

export function useRetomarIa() {
  return useMutation(mutacaoDeRetomar(useQueryClient()));
}
