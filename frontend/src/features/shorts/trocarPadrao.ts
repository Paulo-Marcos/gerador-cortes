import { useMutationState, type QueryClient, type QueryKey } from '@tanstack/react-query';

/** Toda gravação dos padrões do corte: é por ela que o selo do bloco sabe se salvou. */
export const padroesDoCorteKey = (corteId: string) => ['shorts', 'padroes', corteId] as const;

/** O que se escolhe nas linhas: o palco e o gancho do corte, e o gancho do canal. */
type Escolha = 'palco_padrao' | 'gancho_padrao' | 'gancho_do_canal';
export const escolhaKey = (corteId: string, escolha: Escolha) => [...padroesDoCorteKey(corteId), escolha] as const;
/** O palco que o preset escolhido leva ao corte: a única gravação que a tela não mostra. */
export const palcoLevadoKey = (corteId: string) => [...padroesDoCorteKey(corteId), 'palco_levado'] as const;

/**
 * O que está sendo gravado agora, para a tela mostrar já no clique.
 *
 * Sai da própria gravação, e não do cache da leitura: no cache, a releitura disparada por OUTRO
 * controle trazia o valor antigo de volta no meio da gravação.
 */
export function useEscolhaEmGravacao(corteId: string, escolha: Escolha): string | undefined {
  return useMutationState({
    filters: { mutationKey: escolhaKey(corteId, escolha), status: 'pending' },
    select: ({ state }) => state.variables as string,
  }).at(-1);
}

/**
 * Guarda o que o servidor aceitou e só então relê: se a releitura falhar, a tela fica com o
 * valor gravado, e não com o antigo.
 *
 * `aoGravar` mora aqui, e não no `mutate`: lá, sair da tela antes da resposta o perderia.
 */
export function guardarEscolha(
  qc: QueryClient,
  chave: QueryKey,
  escolha: 'palco_padrao' | 'gancho_padrao',
  reler: () => Promise<unknown>,
  aoGravar?: (presetId: string) => void,
) {
  return {
    onSuccess: (_resposta: unknown, presetId: string) => {
      qc.setQueryData(chave, (lido: object | undefined) => lido && { ...lido, [escolha]: presetId });
      aoGravar?.(presetId);
      return reler();
    },
    // A resposta pode ter se perdido depois de gravar: quem diz o que ficou é o servidor.
    onError: () => void qc.invalidateQueries({ queryKey: chave }),
  };
}

/** Pede as leituras de novo e espera todas chegarem. */
export const relerJuntas = (qc: QueryClient, ...chaves: QueryKey[]) =>
  Promise.all(chaves.map((queryKey) => qc.invalidateQueries({ queryKey })));
