import { type QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { avaliacaoBrutoApi, type AvaliacaoBruto } from '@/features/editor/avaliacao/api/avaliacaoBruto';
import type { ProviderIA } from '@/lib/providerIa';
import { type EsperaDaNota, notaACaminho } from './notaNovaACaminho';

// D-447: estado da avaliação automática da ESTRUTURA do bruto. Hook próprio
// (não `hooks/useEditor.ts`, sob lock) — a avaliação observa o bruto, não
// participa da edição dele.

export const avaliacaoBrutoKey = (corteId: string) => ['avaliacao-bruto', corteId] as const;
export const avaliacaoBrutoHistoricoKey = (corteId: string) =>
  ['avaliacao-bruto', corteId, 'historico'] as const;

const esperaDaNotaKey = (corteId: string) => ['avaliacao-bruto-espera', corteId] as const;
const RELER_A_CADA_MS = 5_000;

/** D-1344: o bruto acabou de ficar pronto e a nota dele ainda vem. */
export function esperarNotaNova(qc: QueryClient, corteId: string) {
  qc.setQueryData<EsperaDaNota>(esperaDaNotaKey(corteId), { desde: Date.now() });
}

function useEsperaDaNota(corteId: string) {
  // Só o recado de `esperarNotaNova`: não há o que buscar.
  return useQuery<EsperaDaNota | null>({
    queryKey: esperaDaNotaKey(corteId),
    queryFn: () => null,
    enabled: false,
  }).data;
}

export function useAvaliacaoBruto(corteId: string | undefined) {
  const espera = useEsperaDaNota(corteId ?? '');
  return useQuery({
    queryKey: avaliacaoBrutoKey(corteId ?? ''),
    queryFn: () => avaliacaoBrutoApi.obter(corteId as string),
    enabled: Boolean(corteId),
    refetchInterval: ({ state }) =>
      notaACaminho(espera, state) ? RELER_A_CADA_MS : false,
  });
}

/** A nota do bruto novo ainda não chegou: a que está na tela é do anterior. */
export function useNotaACaminho(corteId: string) {
  const { data, dataUpdatedAt, errorUpdatedAt } = useAvaliacaoBruto(corteId);
  return notaACaminho(useEsperaDaNota(corteId), { data, dataUpdatedAt, errorUpdatedAt });
}

export function useHistoricoAvaliacaoBruto(corteId: string | undefined, habilitado: boolean) {
  return useQuery({
    queryKey: avaliacaoBrutoHistoricoKey(corteId ?? ''),
    queryFn: () => avaliacaoBrutoApi.historico(corteId as string),
    // Só busca a série quando o editor abre o histórico: no uso comum
    // interessa a nota atual, e a série cresce a cada geração de bruto.
    enabled: Boolean(corteId) && habilitado,
  });
}

export function useReavaliarBruto(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (provider: ProviderIA = 'claude') =>
      avaliacaoBrutoApi.reavaliar(corteId, provider),
    onSuccess: (avaliacao: AvaliacaoBruto) => {
      qc.setQueryData(avaliacaoBrutoKey(corteId), avaliacao);
      qc.invalidateQueries({ queryKey: avaliacaoBrutoHistoricoKey(corteId) });
    },
  });
}
