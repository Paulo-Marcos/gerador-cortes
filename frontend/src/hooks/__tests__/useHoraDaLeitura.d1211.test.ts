import { QueryClient } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';

// D-1211: a leitura que saiu do `useQuery` desligado precisa continuar viva: avisar
// quando chega leitura nova, e sem criar consulta no cache. Sem DOM: o hook roda como
// função, e o `useSyncExternalStore` entrega aqui o par que o React usaria.

const h = vi.hoisted(() => ({
  cliente: undefined as unknown,
  assinar: undefined as unknown,
}));

vi.mock('react', async (original) => ({
  ...(await original<typeof import('react')>()),
  useCallback: (funcao: unknown) => funcao,
  useSyncExternalStore: (assinar: unknown, ler: () => unknown) => {
    h.assinar = assinar;
    return ler();
  },
}));
vi.mock('@tanstack/react-query', async (original) => ({
  ...(await original<typeof import('@tanstack/react-query')>()),
  useQueryClient: () => h.cliente,
}));

const { useHoraDaLeitura: lerHora } = await import('../useHoraDaLeitura');

const CHAVE = ['metadado', 'c1'] as const;

describe('hora da leitura em cache (D-1211)', () => {
  it('sem leitura devolve 0 e não cria consulta no cache', () => {
    const cliente = new QueryClient();
    h.cliente = cliente;

    expect(lerHora(CHAVE)).toBe(0);
    expect(cliente.getQueryCache().getAll()).toEqual([]);
  });

  it('avisa quando chega leitura nova e passa a devolver a hora dela', async () => {
    const cliente = new QueryClient();
    h.cliente = cliente;
    lerHora(CHAVE);
    const avisar = vi.fn();
    const parar = (h.assinar as (avisar: () => void) => () => void)(avisar);

    cliente.setQueryData(CHAVE, { id: 'm1' }, { updatedAt: 1_000 });

    await vi.waitFor(() => expect(avisar).toHaveBeenCalled());
    expect(lerHora(CHAVE)).toBe(1_000);
    parar();
    cliente.clear();
  });

  it('para de avisar depois de cancelada a assinatura', async () => {
    const cliente = new QueryClient();
    h.cliente = cliente;
    lerHora(CHAVE);
    const avisar = vi.fn();
    (h.assinar as (avisar: () => void) => () => void)(avisar)();

    cliente.setQueryData(CHAVE, { id: 'm1' });
    await new Promise((resolver) => setTimeout(resolver, 20));

    expect(avisar).not.toHaveBeenCalled();
    cliente.clear();
  });
});
