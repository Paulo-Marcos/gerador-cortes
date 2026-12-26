import { useEffect } from 'react';
import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { linhaDoCortePath } from '@/features/post-production/postProductionNavigation';
import type { ScreenAction } from '@/upgrade/ScreenHeader';
import { shortsApi, type AndamentoDaLive, type FireComBruto } from './shortsApi';

export const FIRES_KEY = ['shorts', 'fires'] as const;
export const ANDAMENTO_DAS_LIVES_KEY = ['shorts', 'lives', 'andamento'] as const;

// D-458: a lista é deliberadamente assíncrona ao pipeline — os candidatos nascem
// na geração do bruto e a curadoria acontece quando o operador quiser. Por isso
// não há refetch agressivo aqui: nada muda enquanto a tela está aberta, a menos
// que outra aba gere um bruto — ou que a fábrica de uma live esteja rodando.
export function useFires(habilitado = true) {
  return useQuery({
    queryKey: FIRES_KEY,
    queryFn: () => shortsApi.listarFires(),
    staleTime: 30_000,
    enabled: habilitado,
  });
}

/** RN-73: o bruto que a tela mostra, para o trecho marcado à mão viajar com ele. */
export const brutoNaTela = (cliente: QueryClient, corteId: string) =>
  cliente
    .getQueryData<Awaited<ReturnType<typeof shortsApi.listarFires>>>(FIRES_KEY)
    ?.fires.find((fire) => fire.corte_id === corteId)?.bruto || undefined;

/** D-1051: as migalhas das duas telas do Fire: a live e, nela, a linha do corte de origem. */
export function rotulosDoFire(fire: FireComBruto | undefined) {
  if (!fire) return [];
  return [
    { texto: fire.projeto_titulo, to: `/projetos/${fire.projeto_id}` },
    { texto: `Corte #${fire.numero}`, to: linhaDoCortePath(fire.projeto_id, fire.corte_id) },
  ];
}

/**
 * O caminho do Fire até a linha do corte, na lista de cortes da live, para as duas telas dele.
 *
 * As migalhas acima apontam para o mesmo lugar, mas a linha do topo só as usa por baixo: na
 * tela não havia onde clicar. Devolve lista para entrar no cabeçalho com `...`: sem o Fire
 * carregado não há destino, e a ação não aparece.
 */
export function acaoVerCorteNaLive(
  fire: FireComBruto | undefined,
  navegar: (destino: string) => void,
): ScreenAction[] {
  if (!fire) return [];
  const destino = linhaDoCortePath(fire.projeto_id, fire.corte_id);
  return [{ icone: 'list', texto: 'Ver o corte na live', onClick: () => navegar(destino) }];
}

export const estaRodando = (live: AndamentoDaLive) =>
  live.etapa === 'baixando' || live.etapa === 'gerando';

/**
 * D-803: o que a fábrica de cada live está fazendo.
 *
 * Só consulta de novo enquanto alguma live roda. E cada passo dela — a live que
 * chegou, um corte a mais pronto, o fim — muda a fila, então a lista de Fires é
 * recarregada nesses momentos, e não num relógio.
 */
export function useAndamentoDasLives() {
  const queryClient = useQueryClient();
  const consulta = useQuery({
    queryKey: ANDAMENTO_DAS_LIVES_KEY,
    queryFn: () => shortsApi.andamentoDasLives(),
    refetchInterval: (query) => (query.state.data?.lives.some(estaRodando) ? 3_000 : false),
  });

  const passos = consulta.data?.lives.map((l) => `${l.projeto_id}:${l.etapa}:${l.feitos}`).join('|');
  useEffect(() => {
    if (passos) void queryClient.invalidateQueries({ queryKey: FIRES_KEY });
  }, [passos, queryClient]);

  return consulta;
}
