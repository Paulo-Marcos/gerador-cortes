import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { projetosApi } from '../api';
import { useReiniciarLive } from '../useProjetos';

// O "Reiniciar" passou a existir também na tela da live, que lê o projeto por outra chave de
// cache. Sem invalidá-la, a live recomeçava e o quadro da falha continuava na tela.

let limpar = async () => undefined as void;
afterEach(async () => {
  await limpar();
  vi.restoreAllMocks();
});

it('reiniciar faz a tela da live e a Biblioteca lerem de novo', async () => {
  const pedido = vi.spyOn(projetosApi, 'reiniciarLive').mockResolvedValue({ message: 'ok' } as never);
  const cliente = new QueryClient();
  cliente.setQueryData(['projeto', 'p1'], { id: 'p1', status: 'erro' });
  cliente.setQueryData(['projeto', 'p2'], { id: 'p2', status: 'erro' });
  cliente.setQueryData(['projetos'], []);
  let reiniciar: ReturnType<typeof useReiniciarLive>;
  function Sonda() {
    reiniciar = useReiniciarLive('p1');
    return null;
  }
  ({ limpar } = montar(<QueryClientProvider client={cliente}><Sonda /></QueryClientProvider>));
  await assentar();
  reiniciar!.mutate('p1');
  await assentar();

  expect(pedido).toHaveBeenCalledWith('p1');
  const velha = (chave: string[]) => cliente.getQueryState(chave)?.isInvalidated;
  expect([velha(['projeto', 'p1']), velha(['projetos']), velha(['projeto', 'p2'])]).toEqual([true, true, false]);
});
