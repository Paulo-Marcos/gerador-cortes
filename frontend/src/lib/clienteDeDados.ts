import { QueryClient } from '@tanstack/react-query';

/**
 * O cliente de dados do app.
 *
 * D-1296: `networkMode: 'always'` porque o backend mora no mesmo PC. De fábrica o TanStack Query
 * pausa leitura e gravação quando o navegador se diz offline, e a tela lia "pausado" como "vazio".
 */
export function criarClienteDeDados(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: 1,
        refetchOnWindowFocus: false,
        networkMode: 'always',
      },
      mutations: { networkMode: 'always' },
    },
  });
}
