import { onlineManager, type QueryClient } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { criarClienteDeDados } from '../clienteDeDados';

// D-1296 · O backend mora no mesmo PC: a queda da internet não o alcança. De fábrica o TanStack
// Query pausa leitura e gravação quando o navegador se diz offline, e a tela lia "pausado" como
// "vazio": "Nenhum corte aprovado" com três aprovados, e o Fire que não gravava nem avisava.

let cliente: QueryClient;
afterEach(() => {
  onlineManager.setOnline(true);
  cliente.clear();
});

describe('o cliente de dados com o navegador offline', () => {
  it('a leitura chega ao backend em vez de ficar pausada', async () => {
    cliente = criarClienteDeDados();
    onlineManager.setOnline(false);
    const buscar = vi.fn(async () => ['corte 1']);

    void cliente.prefetchQuery({ queryKey: ['cortes'], queryFn: buscar });

    await vi.waitFor(() => expect(cliente.getQueryData(['cortes'])).toEqual(['corte 1']));
    expect(buscar).toHaveBeenCalledTimes(1);
    expect(cliente.getQueryState(['cortes'])?.fetchStatus).toBe('idle');
  });

  it('a gravação sai na hora, sem esperar a internet voltar', async () => {
    cliente = criarClienteDeDados();
    onlineManager.setOnline(false);
    const gravar = vi.fn(async () => 'ok');

    const mutacao = cliente.getMutationCache().build(cliente, { mutationFn: gravar });
    void mutacao.execute(undefined);

    await vi.waitFor(() => expect(gravar).toHaveBeenCalledTimes(1));
    await vi.waitFor(() => expect(mutacao.state).toMatchObject({ status: 'success', isPaused: false }));
  });
});

describe('o que já valia no cliente de dados', () => {
  it('uma nova tentativa na leitura e nada de buscar de novo ao voltar para a janela', () => {
    cliente = criarClienteDeDados();
    expect(cliente.getDefaultOptions().queries).toMatchObject({ retry: 1, refetchOnWindowFocus: false });
  });
});
