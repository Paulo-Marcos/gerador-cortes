import { useEffect, useRef } from 'react';
import { type QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { PedidoDeAnalise } from '@/features/diarizacao/analiseComAsDuas';
import { analiseClaudeKey } from '@/features/diarizacao/useDiarizacao';
import { useToast } from '@/components/ui/toaster';
import { mensagemErro } from '@/lib/mensagemErro';
import { cadeiaKey, cortesProjetoKey, exportStatusKey, projetoKey } from '@/shared/chavesDeCache';
import { cadeiaApi } from './api';
import { cadeiaPodeAndar, marcoDaCadeia } from './leituraDaCadeia';

// A cadeia anda no backend, sem gesto que avise a tela: só perguntando se descobre.
const POLL_MS = 3_000;

export function useCadeiaDaAnalise(projetoId: string) {
  const { data } = useQuery({
    queryKey: cadeiaKey(projetoId),
    queryFn: () => cadeiaApi.situacao(projetoId),
    refetchInterval: (query) => (cadeiaPodeAndar(query.state.data) ? POLL_MS : false),
    refetchOnWindowFocus: true,
    retry: false,
  });
  return data;
}

/** A cadeia desta live está rodando? Trava os botões que analisariam em dobro. */
export function useCadeiaEmCurso(projetoId: string): boolean {
  return useCadeiaDaAnalise(projetoId)?.em_curso ?? false;
}

export function relerALive(qc: QueryClient, projetoId: string) {
  void qc.invalidateQueries({ queryKey: cortesProjetoKey(projetoId) });
  void qc.invalidateQueries({ queryKey: exportStatusKey(projetoId) });
  void qc.invalidateQueries({ queryKey: projetoKey(projetoId), exact: true });
  void qc.invalidateQueries({ queryKey: ['projetos'] });
}

/** Relê os cortes a cada etapa que termina, para aparecerem com a tela aberta. */
export function useRelerACadaEtapa(projetoId: string) {
  const qc = useQueryClient();
  const marco = marcoDaCadeia(useCadeiaDaAnalise(projetoId));
  const anterior = useRef({ projetoId, marco });
  useEffect(() => {
    const { projetoId: live, marco: antes } = anterior.current;
    anterior.current = { projetoId, marco };
    if (live === projetoId && antes && marco !== antes) relerALive(qc, projetoId);
  }, [qc, projetoId, marco]);
}

/** "As duas": o backend roda o Claude, o Gemini e os trechos, e a aba pode fechar. Leva a
 *  chave da análise da live para os três botões travarem juntos enquanto o pedido sai. */
export function mutacaoDePedir(
  qc: QueryClient,
  projetoId: string,
  avisar: (texto: string, tom: 'success' | 'error') => void,
) {
  return {
    mutationKey: analiseClaudeKey(projetoId),
    mutationFn: async ({ usarDiarizacao }: PedidoDeAnalise): Promise<void> => {
      const { message } = await cadeiaApi.pedir(projetoId, usarDiarizacao);
      avisar(message, 'success');
    },
    onError: (erro: unknown) =>
      avisar(mensagemErro(erro, 'Não consegui começar a análise.'), 'error'),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: cadeiaKey(projetoId) });
      relerALive(qc, projetoId);
    },
  };
}

export function usePedirACadeia(projetoId: string) {
  const { notify } = useToast();
  return useMutation(
    mutacaoDePedir(useQueryClient(), projetoId, (texto, tone) => notify(texto, { tone })),
  );
}

export function mutacaoDeRepetir(
  qc: QueryClient,
  projetoId: string,
  avisarErro: (texto: string) => void,
) {
  return {
    mutationFn: () => cadeiaApi.repetir(projetoId),
    onError: (erro: unknown) => avisarErro(mensagemErro(erro, 'Não consegui repetir a análise.')),
    onSettled: () => qc.invalidateQueries({ queryKey: cadeiaKey(projetoId) }),
  };
}

export function useRepetirACadeia(projetoId: string) {
  const { notify } = useToast();
  return useMutation(
    mutacaoDeRepetir(useQueryClient(), projetoId, (texto) => notify(texto, { tone: 'error' })),
  );
}
