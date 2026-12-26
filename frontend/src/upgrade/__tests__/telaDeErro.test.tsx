import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { isValidElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import type { RouteObject } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';

// Sem `errorElement`, qualquer falha de uma página caía na tela em inglês do React Router, sem menu.

vi.mock('react-router-dom', async (original) => ({
  ...(await original<typeof import('react-router-dom')>()),
  createBrowserRouter: (rotas: RouteObject[]) => rotas,
}));

const { router } = await import('@/routes');
const { AvisoDaFalha, ErroDaPagina, ErroDoApp } = await import('../TelaDeErro');

const rotas = router as unknown as RouteObject[];
const ehTela = (elemento: unknown, tela: unknown) => isValidElement(elemento) && elemento.type === tela;

describe('as rotas', () => {
  /** Cada página com as telas de erro que a cercam, da mais de fora para a mais de dentro. */
  function paginas(lista: RouteObject[], cercas: unknown[] = []): [string, unknown[]][] {
    return lista.flatMap((r) => {
      const aqui = r.errorElement ? [...cercas, r.errorElement] : cercas;
      return r.children ? paginas(r.children, aqui) : [[r.path ?? 'index', aqui] as [string, unknown[]]];
    });
  }

  it.each(paginas(rotas[0].children ?? []))('%s: o erro fica no miolo, com o menu', (_, cercas) => {
    expect(ehTela(cercas.at(-1), ErroDaPagina)).toBe(true);
  });

  it('o erro da própria casca, e o de uma rota fora dela, também têm a tela do app', () => {
    for (const raiz of rotas) expect(ehTela(raiz.errorElement, ErroDoApp)).toBe(true);
  });
});

describe('o que a tela diz', () => {
  const ver = (causa: Parameters<typeof AvisoDaFalha>[0]['causa'], emAndamento = false) =>
    renderToStaticMarkup(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <AvisoDaFalha causa={causa} emAndamento={emAndamento} detalhe="TypeError: quebrou" aoRecarregar={() => undefined} />
        </ToastProvider>
      </QueryClientProvider>,
    );

  it.each([
    ['atualizado', 'O app foi atualizado'],
    ['sem-resposta', 'O app não está respondendo'],
    ['nao-carregou', 'Esta página não carregou'],
    ['erro', 'Esta página parou por um erro'],
  ] as const)('%s: "%s", com Recarregar e o detalhe para copiar', (causa, titulo) => {
    const html = ver(causa);
    expect(html).toContain(titulo);
    expect(html).toContain('Recarregar');
    expect(html).toContain('Copiar detalhe');
    expect(html).toContain('TypeError: quebrou');
  });

  it('com gravação ou envio em andamento, avisa antes de o operador recarregar', () => {
    expect(ver('atualizado', true)).toContain('em andamento');
    expect(ver('atualizado')).not.toContain('em andamento');
  });

  it('enquanto lê a causa, mostra que está abrindo, e não um erro', () => {
    const html = ver('verificando');
    expect(html).toContain('role="status"');
    expect(html).not.toContain('role="alert"');
  });
});
