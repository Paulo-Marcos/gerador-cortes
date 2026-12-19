import { createElement } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EstadoDeErroProps } from '@/components/ui/estado-de-erro';
import { TooltipProvider } from '@/components/ui/tooltip';
import { ErroDaApi } from '@/shared/api/problem';
import { SEM_BACKEND, esperarEstadoDeErro, quedaDeRede } from '@/shared/qualidade/__tests__/estadoDeErroNaTela';

// D-1297: Buscar lives e Ranking mostravam "Failed to fetch" e o JSON do backend. O mesmo
// valia para os avisos dos botões delas, então a prova dispara cada mutação com erro.

type Mutacao = { onError: (erro: unknown) => void };
const h = vi.hoisted(() => ({
  erros: [] as unknown[],
  subs: [] as string[],
  avisos: [] as string[],
  mutacoes: [] as unknown[],
  erro: null as unknown,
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
vi.mock('@/upgrade/UpgradeChrome', () => ({
  useDefinirChrome: (chrome: { sub: string }) => h.subs.push(chrome.sub),
}));
vi.mock('@/components/ui/toaster', () => ({
  useToast: () => ({ notify: (texto: string) => h.avisos.push(texto) }),
}));
vi.mock('@tanstack/react-query', async (original) => ({
  ...(await original<typeof import('@tanstack/react-query')>()),
  useQuery: () => ({ isLoading: false, isFetching: false, isError: true, isLoadingError: true, data: undefined, error: h.erro, refetch: h.refetch }),
  useMutation: (opcoes: unknown) => {
    h.mutacoes.push(opcoes);
    return { mutate: () => undefined, isPending: false };
  },
}));

const { LiveSearchPage } = await import('../LiveSearchPage');
const { RankingLivesPage } = await import('../RankingLivesPage');

const montar = (tela: React.ReactNode) =>
  renderToStaticMarkup(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <TooltipProvider>{tela}</TooltipProvider>
      </QueryClientProvider>
    </MemoryRouter>,
  );

beforeEach(() => {
  h.erros = [];
  h.subs = [];
  h.avisos = [];
  h.mutacoes = [];
  h.erro = quedaDeRede();
  h.refetch = vi.fn();
});

const TELAS = [
  { tela: 'Buscar lives', no: <LiveSearchPage />, titulo: 'Não foi possível buscar as lives', acoes: 1 },
  { tela: 'Ranking', no: <RankingLivesPage />, titulo: 'Não foi possível carregar o ranking', acoes: 3 },
];

describe.each(TELAS)('D-1297 · $tela quando a consulta falha', ({ no, titulo, acoes }) => {
  it('com o backend fora: a frase do app, e tentar refaz a consulta', () => {
    esperarEstadoDeErro(montar(no), h.erros as EstadoDeErroProps[], titulo).aoTentar?.();
    expect(h.refetch).toHaveBeenCalledTimes(1);
  });

  it('com o backend respondendo erro: só a frase dele', () => {
    h.erro = new ErroDaApi(500, '{"detail":"youtube_api_key não configurada no .env"}', 'Internal Server Error');
    const html = montar(no);
    expect((h.erros as EstadoDeErroProps[])[0].motivo).toBe('youtube_api_key não configurada no .env');
    expect(html).not.toContain('Internal Server Error');
  });

  it('não conta zero lives quando não sabe quantas são', () => {
    const html = montar(no);
    expect(html).not.toContain('0 live(s)');
    expect(h.subs.at(-1)).not.toMatch(/\b0\b/);
  });

  it('os botões da tela avisam com a mesma frase', () => {
    montar(no);
    expect(h.mutacoes).toHaveLength(acoes);
    (h.mutacoes as Mutacao[]).forEach((m) => m.onError(quedaDeRede()));
    expect(h.avisos).toEqual(Array(acoes).fill(SEM_BACKEND));
  });
});
