// RN-56: a conferência da legenda, do lado da tela.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, dados } from '@/shared/api';

export const CONFERENCIA_KEY = ['shorts', 'conferencia-da-legenda'] as const;

const CONFERINDO_MS = 2_000;
// Parada, ainda pergunta de vez em quando: a conferência começa sozinha quando um render
// termina, e nenhum clique desta tela avisa isso.
const PARADA_MS = 20_000;

export function intervaloDaLeitura(conferindo: boolean | undefined): number {
  return conferindo ? CONFERINDO_MS : PARADA_MS;
}

export function useConferencias() {
  return useQuery({
    queryKey: CONFERENCIA_KEY,
    queryFn: () => dados(api.GET('/api/shorts/conferencia-da-legenda')),
    refetchInterval: ({ state }) => intervaloDaLeitura(state.data?.conferindo),
  });
}

export function usePedirConferencia() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: (short_ids: string[]) =>
      dados(api.POST('/api/shorts/conferencia-da-legenda', { body: { short_ids } })),
    onSettled: () => cliente.invalidateQueries({ queryKey: CONFERENCIA_KEY }),
  });
}

export function usePararConferencia() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: () => dados(api.POST('/api/shorts/conferencia-da-legenda/parar')),
    onSettled: () => cliente.invalidateQueries({ queryKey: CONFERENCIA_KEY }),
  });
}
