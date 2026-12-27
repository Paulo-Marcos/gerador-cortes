import { useEffect } from 'react';
import { useMutationState, useQueryClient, type QueryClient, type QueryKey } from '@tanstack/react-query';

/** Toda gravação dos padrões do corte: é por ela que o selo do bloco sabe se salvou. */
export const padroesDoCorteKey = (corteId: string) => ['shorts', 'padroes', corteId] as const;

export type LinhaDeGravacao = 'palco' | 'gancho';
type Gesto = 'padrao' | 'seguir' | 'live' | 'canal' | 'ajustes';
/** O que cada controle grava. A linha vem antes do gesto: é por ela que se acha o erro a mostrar. */
export const gravacaoKey = (corteId: string, linha: LinhaDeGravacao, ...gesto: Gesto[]) =>
  [...padroesDoCorteKey(corteId), linha, ...gesto] as const;
/** O palco que o preset escolhido leva ao corte: a única gravação que a tela não mostra. */
export const palcoLevadoKey = (corteId: string) => [...padroesDoCorteKey(corteId), 'levado'] as const;

/**
 * O que está sendo gravado agora, para a tela mostrar já no clique.
 *
 * Sai da própria gravação, e não do cache da leitura: no cache, a releitura disparada por OUTRO
 * controle trazia o valor antigo de volta no meio da gravação.
 */
export function useEscolhaEmGravacao(corteId: string, linha: LinhaDeGravacao, gesto: 'padrao' | 'live' | 'canal'): string | undefined {
  return useMutationState({
    filters: { mutationKey: gravacaoKey(corteId, linha, gesto), status: 'pending' },
    select: ({ state }) => state.variables as string,
  }).at(-1);
}

/**
 * Por que a última gravação da linha falhou; a que deu certo depois apaga o aviso.
 *
 * Sai do registro das gravações, e não do controle: assim o motivo continua escrito para quem
 * saiu da tela e voltou.
 */
export function useErroDaLinha(corteId: string, linha: LinhaDeGravacao): unknown {
  const gravacoes = useQueryClient().getMutationCache();
  const daLinha = useMutationState({
    filters: { mutationKey: gravacaoKey(corteId, linha) },
    select: ({ state }) => ({ status: state.status, erro: state.error }),
  });
  const ultima = daLinha.at(-1);
  // O registro esquece cada gravação no seu tempo, e a que deu certo no editor já fechado sai
  // antes da que falhou aqui: a falha superada voltava a ser a última. Ela sai na hora.
  const superadas = ultima?.status === 'success' && daLinha.some(({ status }) => status === 'error');
  useEffect(() => {
    if (!superadas) return;
    const falhas = gravacoes.findAll({ mutationKey: gravacaoKey(corteId, linha), status: 'error' });
    falhas.forEach((falha) => gravacoes.remove(falha));
  }, [superadas, gravacoes, corteId, linha]);
  return ultima?.erro;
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
