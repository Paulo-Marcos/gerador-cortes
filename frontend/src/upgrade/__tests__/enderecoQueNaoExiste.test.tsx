import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { isValidElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, type RouteObject, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ErroDaApi } from '@/shared/api';

// As listas da API respondem vazio para um id que não existe, e o endereço errado virava uma
// live (ou um Fire) válida e sem cortes. Agora a rota pergunta antes se ela existe.

const h = vi.hoisted(() => ({ recusa: null as unknown, chrome: undefined as unknown }));
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', async (original) => ({
  ...(await original<typeof import('@/features/projeto-detalhe/useProjetoDetalhe')>()),
  useProjeto: () => ({ failureReason: h.recusa }),
}));
vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<typeof import('@/features/editor/useCortes')>()),
  useCorte: () => ({ failureReason: h.recusa }),
}));
vi.mock('../UpgradeChrome', async (original) => ({
  ...(await original<typeof import('../UpgradeChrome')>()),
  useDefinirChrome: (chrome: unknown) => {
    h.chrome = chrome;
  },
}));
vi.mock('react-router-dom', async (original) => ({
  ...(await original<typeof import('react-router-dom')>()),
  createBrowserRouter: (rotas: RouteObject[]) => rotas,
}));

const { SoFireQueExiste, SoLiveQueExiste } = await import('../SoOQueExiste');
const { router } = await import('@/routes');

beforeEach(() => {
  h.recusa = null;
  h.chrome = undefined;
});

const abrir = (guarda: ReactNode) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/nada']}>
        <Routes>
          <Route element={guarda}>
            <Route path="/nada" element={<p>a tela</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

const CASOS = [
  ['live', <SoLiveQueExiste key="l" />, 'Live não encontrada', 'Ir para a Biblioteca'],
  ['Fire', <SoFireQueExiste key="f" />, 'Fire não encontrado', 'Ir para Shorts'],
] as const;

describe.each(CASOS)('o endereço de %s que não existe', (_, guarda, titulo, saida) => {
  it('diz que não encontrou, oferece a saída e não abre a tela', () => {
    h.recusa = new ErroDaApi(404, '', 'Not Found');
    const html = abrir(guarda);
    expect(html).toContain(titulo);
    expect(html).toContain(saida);
    expect(html).not.toContain('a tela');
    expect(h.chrome).toMatchObject({ titulo });
  });

  it('o que existe, ou ainda está chegando, abre a tela', () => {
    expect(abrir(guarda)).toBe('<p>a tela</p>');
  });

  it('com a API fora do ar ninguém sabe se existe: a falha fica com a tela', () => {
    for (const recusa of [new TypeError('Failed to fetch'), new ErroDaApi(500, '', 'Erro')]) {
      h.recusa = recusa;
      expect(abrir(guarda)).toBe('<p>a tela</p>');
    }
  });
});

describe('as rotas', () => {
  /** Cada caminho com o que está em volta dele. */
  function caminhos(rotas: RouteObject[], emVolta: unknown[] = []): [string, unknown[]][] {
    return rotas.flatMap((r) => {
      const aqui = isValidElement(r.element) ? [...emVolta, r.element.type] : emVolta;
      return [...(r.path ? [[r.path, emVolta] as [string, unknown[]]] : []), ...caminhos(r.children ?? [], aqui)];
    });
  }
  const todas = caminhos(router as unknown as RouteObject[]);

  it.each([
    ['projetos/:id', SoLiveQueExiste, 7],
    ['shorts/:corteId', SoFireQueExiste, 2],
  ])('toda tela de %s passa pela pergunta', (prefixo, guarda, quantas) => {
    const telas = todas.filter(([caminho]) => caminho.startsWith(prefixo));
    expect(telas).toHaveLength(quantas);
    for (const [caminho, emVolta] of telas) expect(emVolta, caminho).toContain(guarda);
  });
});
