import { useMutationState, useQuery } from '@tanstack/react-query';
import type { PalcoDoEscopoEdicao } from '@/features/channels/api/canais';
import { api, dados } from '@/shared/api';
import { useLayoutPresets } from '@/shared/palco/useLayoutPresets';
import { escolhaKey, palcoLevadoKey, useEscolhaEmGravacao } from './trocarPadrao';
import { useArranjosDePalco, useGanchoPadrao, usePalcoDoCorte, usePalcoPadrao, useShortsDoCorte } from './useShortsDoCorte';

// O que o bloco dos padrões precisa ler, e em que pé cada leitura está. "Ainda não li" e "não
// consegui ler" não são "não há": dizer o valor de fábrica nessa hora era mentir sobre o corte.

export const GANCHO_DO_CANAL_KEY = ['shorts', 'gancho-padrao-do-canal'] as const;
export const URL_DO_GANCHO_DO_CANAL = '/api/presets/gancho/padrao-do-canal';

export function useGanchoDoCanal() {
  return useQuery({
    queryKey: GANCHO_DO_CANAL_KEY,
    queryFn: async () => (await dados(api.GET(URL_DO_GANCHO_DO_CANAL))).preset_id,
  });
}

/** O palco padrão com a escolha que ainda está sendo gravada por cima. */
export function usePalcoNaTela(corteId: string) {
  const { data } = usePalcoPadrao(corteId);
  const gravando = useEscolhaEmGravacao(corteId, 'palco_padrao');
  return { palco: data && { ...data, palco_padrao: gravando ?? data.palco_padrao }, gravando: gravando !== undefined };
}

interface Leitura {
  data: unknown;
  isError: boolean;
}

/** O que dizer no lugar de um valor que depende destas leituras; `null` = todas chegaram. */
export function oQueFalta(...leituras: Leitura[]): string | null {
  const faltam = leituras.filter((leitura) => leitura.data === undefined);
  if (faltam.length === 0) return null;
  return faltam.some((leitura) => leitura.isError) ? 'não consegui ler' : 'carregando…';
}

export function useLeiturasDosPadroes(corteId: string) {
  const palco = usePalcoPadrao(corteId);
  const gancho = useGanchoPadrao(corteId);
  const leituras = [
    palco, gancho, useGanchoDoCanal(), useShortsDoCorte(corteId),
    useLayoutPresets({ tipo: 'palco_short' }), useArranjosDePalco(corteId), usePalcoDoCorte(corteId),
  ];
  return {
    falharam: leituras.filter((leitura) => leitura.isError),
    carregando: palco.isLoading || gancho.isLoading,
  };
}

/**
 * O palco do preset que não chegou ao corte. As linhas mostram o preset escolhido, e nada nelas
 * diria que o cabeçalho e o contorno dele ficaram para trás: por isso só some ao dar certo, ou
 * quando outro palco é escolhido.
 */
export function usePalcoNaoLevado(corteId: string) {
  const daGravacao = { select: ({ state }: { state: { status: string; submittedAt: number; error: unknown; variables: unknown } }) => state };
  const levado = useMutationState({ filters: { mutationKey: palcoLevadoKey(corteId) }, ...daGravacao }).at(-1);
  const escolhido = useMutationState({ filters: { mutationKey: escolhaKey(corteId, 'palco_padrao'), status: 'success' }, ...daGravacao }).at(-1);
  if (levado?.status !== 'error' || (escolhido && escolhido.submittedAt > levado.submittedAt)) return null;
  return { erro: levado.error, corpo: levado.variables as PalcoDoEscopoEdicao };
}
