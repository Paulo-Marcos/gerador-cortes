import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { assentar, montar } from '../../__tests__/domMinimo';
import { useCenasEmGeracao } from '../../useGeracoesDaIa';

// A Pós aberta sem `?corte=` pedia `/api/claude/corte//cenas-em-geracao` e recebia 404.

const h = vi.hoisted(() => ({ status: vi.fn() }));
vi.mock('@/features/ia', async (original) => ({
  ...(await original<typeof import('@/features/ia')>()),
  geracaoIaApi: { cenasEmGeracao: h.status },
}));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: () => undefined }) }));

function Sonda({ corteId }: { corteId: string }) {
  useCenasEmGeracao(corteId, 'p1');
  return null;
}

let limpar: () => Promise<void> = async () => undefined;
afterEach(() => limpar());

it.each([
  ['sem corte, não pergunta nada', '', 0],
  ['com corte, pergunta por ele', 'c1', 1],
])('%s', async (_, corteId, vezes) => {
  h.status.mockReset().mockResolvedValue({ corte_id: corteId, em_geracao: false });
  ({ limpar } = montar(
    <QueryClientProvider client={new QueryClient()}>
      <Sonda corteId={corteId} />
    </QueryClientProvider>,
  ));
  await assentar();
  expect(h.status).toHaveBeenCalledTimes(vezes);
});
