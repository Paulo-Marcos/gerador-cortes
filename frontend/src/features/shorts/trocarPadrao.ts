import type { QueryClient, QueryKey } from '@tanstack/react-query';

/** Toda gravação dos padrões do corte: é por ela que o selo do bloco sabe se salvou. */
export const padroesDoCorteKey = (corteId: string) => ['shorts', 'padroes', corteId] as const;

type Padrao = { disponiveis: { id: string; nome: string }[] };

/**
 * O padrão escolhido vale na tela já no clique, e volta ao anterior se a gravação falhar.
 *
 * Esperando a resposta, o select mostrava o preset ANTIGO enquanto gravava o novo.
 * `aoGravar` mora aqui, e não no `mutate`: lá, sair da tela antes da resposta o perderia.
 */
export function trocarNaHora(
  qc: QueryClient,
  chave: QueryKey,
  campo: 'palco_padrao' | 'gancho_padrao',
  reler: () => Promise<unknown>,
  aoGravar?: (presetId: string) => void,
) {
  return {
    onMutate: async (presetId: string) => {
      await qc.cancelQueries({ queryKey: chave });
      const anterior = qc.getQueryData<Padrao>(chave);
      if (anterior) {
        const nome = anterior.disponiveis.find((preset) => preset.id === presetId)?.nome ?? '';
        qc.setQueryData(chave, { ...anterior, [campo]: presetId, nome });
      }
      return { anterior };
    },
    onSuccess: (_resposta: unknown, presetId: string) => {
      aoGravar?.(presetId);
      return reler();
    },
    onError: (_erro: Error, _presetId: string, antes: { anterior: Padrao | undefined } | undefined) => {
      if (antes?.anterior) qc.setQueryData(chave, antes.anterior);
      void qc.invalidateQueries({ queryKey: chave });
    },
  };
}

/** Pede as leituras de novo e espera todas chegarem. */
export const relerJuntas = (qc: QueryClient, ...chaves: QueryKey[]) =>
  Promise.all(chaves.map((queryKey) => qc.invalidateQueries({ queryKey })));
