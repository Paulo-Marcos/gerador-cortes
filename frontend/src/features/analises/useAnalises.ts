// E-022: camada de I/O (react-query) da Área de Análises. Mantém as abas
// "burras" — os componentes só consomem estes hooks, sem tocar em fetch direto.
import { queryOptions, useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { projetosApi } from '@/features/projetos/api';
import {
  analisesApi,
  type LevantamentoDuracao,
  type LevantamentoTitulo,
  type TelemetriaProjeto,
  type YoutubeStatsStatus,
  type YoutubeStatsSyncResult,
} from './api';
import type { Projeto } from '@/types/models';
import { FRENTE_AO_CANAL_KEY } from './useFrenteAoCanal';

const PROJETOS_KEY = ['analises', 'projetos'] as const;
const YT_STATUS_KEY = ['analises', 'youtube-status'] as const;
const YT_DURACAO_KEY = ['analises', 'youtube-duracao-retencao'] as const;
const YT_TITULO_KEY = ['analises', 'youtube-titulo-desempenho'] as const;
const telemetriaKey = (projetoId: string | null) => ['analises', 'telemetria', projetoId] as const;

/** Lista de projetos para o seletor da aba Proposta × Final. */
export function useProjetosAnalises() {
  return useQuery<Projeto[]>({
    queryKey: PROJETOS_KEY,
    queryFn: projetosApi.listarProjetos,
    staleTime: 30_000,
  });
}

/** Telemetria proposta×final de UM projeto (desabilitada sem seleção). */
export function useTelemetriaCortes(projetoId: string | null) {
  return useQuery<TelemetriaProjeto>({
    queryKey: telemetriaKey(projetoId),
    queryFn: () => analisesApi.obterTelemetriaCortes(projetoId as string),
    enabled: !!projetoId,
  });
}

const PERGUNTA_ENQUANTO_PENDENTE_MS = 10_000;

/**
 * RN-57: com o YouTube por reconectar, pergunta de novo sozinho, para o aviso sumir quando
 * o login terminar. Resolvida a falha, os levantamentos guardados são de antes da
 * sincronização e se refazem.
 */
export function statusDoYoutube(qc: QueryClient) {
  return queryOptions<YoutubeStatsStatus>({
    queryKey: YT_STATUS_KEY,
    queryFn: async () => {
      const antes = qc.getQueryData<YoutubeStatsStatus>(YT_STATUS_KEY);
      const agora = await analisesApi.obterYoutubeStatsStatus();
      if (antes?.falha && !agora.falha) {
        void qc.invalidateQueries({ queryKey: YT_DURACAO_KEY });
        void qc.invalidateQueries({ queryKey: YT_TITULO_KEY });
        void qc.invalidateQueries({ queryKey: FRENTE_AO_CANAL_KEY });
      }
      return agora;
    },
    staleTime: 30_000,
    refetchInterval: (query) =>
      query.state.data?.falha?.precisa_reautorizar ? PERGUNTA_ENQUANTO_PENDENTE_MS : false,
  });
}

/** Status do último sync do YouTube + lista de vídeos. */
export function useYoutubeStatsStatus() {
  return useQuery(statusDoYoutube(useQueryClient()));
}

export function useLevantamentoDuracao() {
  return useQuery<LevantamentoDuracao[]>({
    queryKey: YT_DURACAO_KEY,
    queryFn: async () => (await analisesApi.levantamentoDuracaoRetencao()).faixas,
    staleTime: 30_000,
  });
}

export function useLevantamentoTitulo() {
  return useQuery<LevantamentoTitulo[]>({
    queryKey: YT_TITULO_KEY,
    queryFn: async () => (await analisesApi.levantamentoTituloDesempenho()).grupos,
    staleTime: 30_000,
  });
}

/**
 * Dispara o sync. O status sempre é refeito (D-994: é nele que a falha aparece);
 * os levantamentos só quando o backend aceitou o disparo (status !== 'erro') —
 * sync com token/escopo faltando não muda dados.
 */
export function useSincronizarYoutube() {
  const qc = useQueryClient();
  return useMutation<YoutubeStatsSyncResult>({
    mutationFn: analisesApi.sincronizarYoutubeStats,
    onSuccess: (resultado) => {
      qc.invalidateQueries({ queryKey: YT_STATUS_KEY });
      if (resultado.status !== 'erro') {
        qc.invalidateQueries({ queryKey: YT_DURACAO_KEY });
        qc.invalidateQueries({ queryKey: YT_TITULO_KEY });
        qc.invalidateQueries({ queryKey: FRENTE_AO_CANAL_KEY });
      }
    },
  });
}
