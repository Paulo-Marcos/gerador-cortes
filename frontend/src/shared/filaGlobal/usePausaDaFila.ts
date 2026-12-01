import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { filaGlobalApi } from './api';

// D-1145 (DIRECAO §7.11): "Pausar a fila" no pé da gaveta. O estado mora no backend, e não
// na aba: é por isso que recarregar a página não despausa a fila.

export const PAUSA_KEY = ['fila-de-render', 'pausa'] as const;

const POLL_MS = 5_000;

export interface PausaDaFila {
  pausada: boolean;
}

/** Pede ao backend a mudança e devolve o estado que ele confirmou. */
export function mudarPausa(pausar: boolean): Promise<PausaDaFila> {
  return pausar ? filaGlobalApi.pausarFila() : filaGlobalApi.retomarFila();
}

export function usePausaDaFila(ativa: boolean) {
  const cliente = useQueryClient();
  const consulta = useQuery({
    queryKey: PAUSA_KEY,
    queryFn: filaGlobalApi.pausaDaFila,
    // Lida só com a gaveta aberta; outra aba pode ter pausado, daí o poll.
    enabled: ativa,
    refetchInterval: ativa ? POLL_MS : false,
  });
  const mudanca = useMutation({
    mutationFn: mudarPausa,
    onSuccess: (estado) => cliente.setQueryData(PAUSA_KEY, estado),
  });
  const pausada = consulta.data?.pausada;
  return {
    /** `undefined` até o backend responder: a tela não chuta um estado. */
    pausada,
    mudando: mudanca.isPending,
    alternar: () => {
      if (pausada !== undefined) mudanca.mutate(!pausada);
    },
  };
}
