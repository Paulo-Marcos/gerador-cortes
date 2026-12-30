// RN-84: grava o controle da fila de um destino e refaz a frase que o descreve.
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { escalonamentoApi, type ControleDaFila } from '@/features/channels/api/escalonamento';
import { FILAS_KEY } from '@/features/shorts/FrasesDaFila';
import { ESCALONAMENTO_KEY, SUGESTOES_KEY } from './useEscalonamento';

export function useSalvarFila() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ destino, fila }: { destino: string; fila: ControleDaFila }) =>
      escalonamentoApi.salvarFila(destino, fila),
    onSuccess: (dados) => {
      qc.setQueryData(ESCALONAMENTO_KEY, dados);
      void qc.invalidateQueries({ queryKey: FILAS_KEY });
      void qc.invalidateQueries({ queryKey: SUGESTOES_KEY });
    },
  });
}
