import { createElement } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EstadoDeErroProps } from '@/components/ui/estado-de-erro';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import { esperarEstadoDeErro, quedaDeRede } from '@/shared/qualidade/__tests__/estadoDeErroNaTela';

// D-1297: a D-1204 deu o estado de erro a Shorts e Prontos; a Curadoria e a Prateleira do
// Fire ficaram com "Failed to fetch" num parágrafo, sem botão.

const h = vi.hoisted(() => ({
  erros: [] as unknown[],
  chrome: [] as unknown[],
  falhaDoDisparo: null as unknown,
  refetch: null as unknown as () => void,
}));

vi.mock('@/components/ui/estado-de-erro', async (original) => {
  const real = await original<typeof import('@/components/ui/estado-de-erro')>();
  return {
    EstadoDeErro: (props: EstadoDeErroProps) => {
      h.erros.push(props);
      return createElement(real.EstadoDeErro, props);
    },
  };
});
vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: (chrome: unknown) => h.chrome.push(chrome),
}));
vi.mock('../useShortsDoCorte', async (original) => {
  const disparo = () => ({
    mutate: () => undefined, isPending: false, isError: h.falhaDoDisparo !== null, error: h.falhaDoDisparo,
  });
  return {
    ...(await original<typeof import('../useShortsDoCorte')>()),
    useShortsDoCorte: () => ({
      isLoading: false, isError: true, data: undefined, error: quedaDeRede(), refetch: h.refetch,
    }),
    useCriarShortManual: disparo,
    useRenderizarShort: disparo,
  };
});

const { default: FireDetalhePage } = await import('../FireDetalhePage');
const { default: WorkspaceDoFirePage } = await import('../WorkspaceDoFirePage');

const montar = (no: React.ReactNode) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <TooltipProvider>
          <MemoryRouter initialEntries={['/shorts/c1']}>
            <Routes>
              <Route path="/shorts/:corteId" element={no} />
            </Routes>
          </MemoryRouter>
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );

beforeEach(() => {
  h.erros = [];
  h.chrome = [];
  h.falhaDoDisparo = null;
  h.refetch = vi.fn();
});

describe('D-1297 · Curadoria e Prateleira com o backend fora', () => {
  it.each([
    ['Curadoria', <FireDetalhePage />, 'Não consegui carregar os candidatos'],
    ['Prateleira', <WorkspaceDoFirePage />, 'Não consegui carregar os shorts'],
  ])('%s: a frase do app, e tentar refaz a consulta', (_tela, no, titulo) => {
    esperarEstadoDeErro(montar(no), h.erros as EstadoDeErroProps[], titulo).aoTentar?.();
    expect(h.refetch).toHaveBeenCalledTimes(1);
  });

  it('a Prateleira não conta zero prontos quando não sabe quantos são', () => {
    montar(<WorkspaceDoFirePage />);
    const { sub, barra } = h.chrome.at(-1) as { sub: string; barra: { primario: { texto: string; desabilitado: boolean } } };
    expect(sub).not.toMatch(/\b0\b/);
    expect(barra.primario.texto).not.toContain('Nada pronto');
    expect(barra.primario.desabilitado).toBe(true);
  });

  it('a Curadoria não manda gerar o bruto quando o que falta é a resposta', () => {
    expect(montar(<FireDetalhePage />)).not.toContain('gere o bruto');
  });

  it('a Curadoria diz a mesma frase quando criar ou renderizar não sai do lugar', () => {
    h.falhaDoDisparo = quedaDeRede();
    const html = montar(<FireDetalhePage />);
    expect(html).toContain('Não consegui iniciar.');
    expect(html).not.toContain('Failed to fetch');
  });
});
