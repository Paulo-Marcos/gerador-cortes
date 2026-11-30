import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, describe, expect, it } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { umDe, useParametrosDaUrl } from '@/shared/url/useParametrosDaUrl';

// D-1202 (DIRECAO §8.2) · Aba e filtro moram na URL: colar o link abre no mesmo estado, e o
// voltar do navegador desfaz a escolha. Aqui, a regra com o roteador de verdade; que cada
// tela a usa está nos testes `*NaUrl.d1202` dela.

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

async function abrir(entrada: string) {
  let hook!: ReturnType<typeof useParametrosDaUrl>;
  function Sonda() {
    hook = useParametrosDaUrl();
    return null;
  }
  const roteador = createMemoryRouter([{ path: '/tela', element: <Sonda /> }], {
    initialEntries: [entrada],
  });
  ({ limpar } = montar(<RouterProvider router={roteador} />));
  await assentar();
  return {
    parametros: () => hook[0].toString(),
    gravar: async (...args: Parameters<ReturnType<typeof useParametrosDaUrl>[1]>) => {
      hook[1](...args);
      await assentar();
    },
    andar: async (passos: number) => {
      await roteador.navigate(passos);
      await assentar();
    },
    /** Duas gravações no mesmo gesto, antes de a tela redesenhar. */
    gravarDuasVezes: async (mudancas: Record<string, string | null>) => {
      hook[1](mudancas);
      hook[1](mudancas);
      await assentar();
    },
    url: () => roteador.state.location.search,
  };
}

describe('D-1202 · o estado da tela na URL', () => {
  it('o link colado (ou a página recarregada) abre com o que a URL diz', async () => {
    const tela = await abrir('/tela?aba=aplicacao');
    expect(tela.parametros()).toBe('aba=aplicacao');
  });

  it('a escolha vai para a URL, e o voltar e o avançar a desfazem e refazem', async () => {
    const tela = await abrir('/tela');
    await tela.gravar({ filtro: 'prontos' });
    expect(tela.url()).toBe('?filtro=prontos');
    await tela.gravar({ filtro: 'novos' });

    await tela.andar(-1);
    expect(tela.parametros()).toBe('filtro=prontos');
    await tela.andar(-1);
    expect(tela.parametros()).toBe('');
    await tela.andar(1);
    expect(tela.parametros()).toBe('filtro=prontos');
  });

  it('valor nulo ou vazio sai da URL, e o que não foi citado fica', async () => {
    const tela = await abrir('/tela?filtro=prontos&busca=pix&corte=7');
    await tela.gravar({ filtro: null, busca: '' });
    expect(tela.url()).toBe('?corte=7');
  });

  it('texto digitado não cria passo no histórico: o voltar não passa letra por letra', async () => {
    const tela = await abrir('/tela');
    await tela.gravar({ filtro: 'prontos' });
    await tela.gravar({ busca: 'p' }, { digitando: true });
    await tela.gravar({ busca: 'pi' }, { digitando: true });
    await tela.gravar({ busca: 'pix' }, { digitando: true });
    expect(tela.url()).toBe('?filtro=prontos&busca=pix');

    await tela.andar(-1);
    expect(tela.url()).toBe('');
  });

  it('gravar o que já vale não empilha: um voltar basta', async () => {
    const tela = await abrir('/tela');
    await tela.gravar({ filtro: 'prontos' });
    await tela.gravar({ filtro: 'prontos' });

    await tela.andar(-1);
    expect(tela.url()).toBe('');
  });

  it('o mesmo gesto repetido antes do redesenho empilha uma vez só (a aba do Radix chama no clique e no foco)', async () => {
    const tela = await abrir('/tela');
    await tela.gravarDuasVezes({ aba: 'aplicacao' });
    expect(tela.url()).toBe('?aba=aplicacao');

    await tela.andar(-1);
    expect(tela.url()).toBe('');
  });

  it('depois de voltar, a mesma escolha grava de novo', async () => {
    const tela = await abrir('/tela');
    await tela.gravar({ aba: 'aplicacao' });
    await tela.andar(-1);
    await tela.gravar({ aba: 'aplicacao' });
    expect(tela.url()).toBe('?aba=aplicacao');
  });

  it('o texto com acento, espaço no fim e "&" volta igual', async () => {
    const tela = await abrir('/tela');
    await tela.gravar({ busca: 'inflação & juros ' }, { digitando: true });
    expect(new URLSearchParams(tela.url()).get('busca')).toBe('inflação & juros ');
  });

  it('valor que a tela não conhece cai no padrão dela', () => {
    const aceitos = ['todos', 'prontos'] as const;
    expect(umDe('prontos', aceitos, 'todos')).toBe('prontos');
    expect(umDe('qualquer', aceitos, 'todos')).toBe('todos');
    expect(umDe(null, aceitos, 'todos')).toBe('todos');
  });
});
