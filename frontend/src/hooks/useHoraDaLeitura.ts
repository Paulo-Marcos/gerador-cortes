import { useCallback, useSyncExternalStore } from 'react';
import { notifyManager, type QueryKey, useQueryClient } from '@tanstack/react-query';

/**
 * A hora (ms) da última leitura do que está em cache nesta chave; 0 se ainda não veio.
 * Serve de versão para a URL de um arquivo regravado com o mesmo nome (D-968, D-969).
 *
 * D-1211: só escuta o cache, sem criar consulta. Um `useQuery` desligado e sem
 * `queryFn` escreve erro no console a cada render. `skipToken` calaria o erro, mas
 * toda consulta grava as próprias opções na query que divide com quem busca, e um
 * refetch poderia ficar sem função para chamar.
 *
 * D-1258: assina pelo `batchCalls`, como o D-1235 fez no `useSincronia`. O cache avisa
 * na hora, e uma consulta criada no render de outro componente é um aviso que nasce no
 * meio daquele render; avisado ali, o React mandava redesenhar quem lê a hora ("Cannot
 * update a component while rendering a different component"). O `batchCalls` entrega
 * depois, fora do render, como o próprio `useQuery` faz com os seus observadores.
 */
export function useHoraDaLeitura(chave: QueryKey): number {
  const cliente = useQueryClient();
  const assinar = useCallback(
    (avisar: () => void) => cliente.getQueryCache().subscribe(notifyManager.batchCalls(avisar)),
    [cliente],
  );
  const ler = () => cliente.getQueryState(chave)?.dataUpdatedAt ?? 0;
  return useSyncExternalStore(assinar, ler, ler);
}
