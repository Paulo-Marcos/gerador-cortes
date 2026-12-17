import { createElement } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EstadoDeErroProps } from '@/components/ui/estado-de-erro';
import { SEM_BACKEND, esperarEstadoDeErro, quedaDeRede } from '@/shared/qualidade/__tests__/estadoDeErroNaTela';

// D-1297: a Pós não olhava `isError`. Sem o corte, caía em "Carregando cenas..." e ficava lá.

type Consulta = { isLoading: boolean; isError: boolean; error: unknown; data: unknown; refetch: () => void };
const h = vi.hoisted(() => ({
  erros: [] as unknown[],
  avisos: [] as string[],
  abriu: false,
  corte: null as unknown,
  cortes: null as unknown,
  render: null as { aoFalharAoIniciar: (erro: unknown) => void } | null,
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
vi.mock('@/components/ui/toaster', () => ({
  useToast: () => ({ notify: (texto: string) => h.avisos.push(texto) }),
}));
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({
  useProjeto: () => ({ data: undefined }),
  useExportStatus: () => ({ data: { cortes: [] }, refetch: () => undefined }),
}));
vi.mock('@/features/editor/useRender', () => ({
  useRenderFinal: (_corte: string, opcoes: { aoFalharAoIniciar: (erro: unknown) => void }) => {
    h.render = opcoes;
    return { renderFinal: { isPending: false }, pipelineStatus: { data: undefined }, pedir: () => undefined };
  },
  useStudioUrl: () => ({ mutate: () => undefined }),
}));
vi.mock('@/features/editor/useBruto', () => ({
  useGerarBruto: () => ({ mutate: () => undefined, isPending: false }),
  useStatusBruto: () => ({ data: undefined }),
}));
vi.mock('@/features/editor/useCortes', () => ({
  useCorte: () => h.corte,
  useCortesProjeto: () => h.cortes,
  useAtualizarCorte: () => ({ mutate: () => undefined, isPending: false }),
  useToggleFire: () => ({ mutate: () => undefined, isPending: false }),
}));
vi.mock('@/features/settings', () => ({ useVelocidadePlayerPadrao: () => 1 }));
vi.mock('@/features/editor/fase2/EditorFase2', () => ({ EditorFase2: () => null }));
vi.mock('@/features/metadata/MetadadosDoCorteModal', () => ({
  MetadadosDoCorteModal: () => null,
  statusMinimo: () => ({}),
}));
vi.mock('@/features/editor/BancadaChrome', () => ({
  BancadaChrome: () => {
    h.abriu = true;
    return null;
  },
}));

const { ScenesPostProductionPage } = await import('../ScenesPostProductionPage');

const CORTE = { id: 'c1', numero: 1, status: 'aprovado', inicio_seg: 0, fim_seg: 60, desvios: [], cenas_remotion: [] };
const certa = (data: unknown): Consulta => ({ isLoading: false, isError: false, error: null, data, refetch: vi.fn() });
const caida = (data?: unknown): Consulta => ({ ...certa(data), isError: true, error: quedaDeRede() });
const parada = (): Consulta => certa(undefined);

const montar = (busca = '?corte=c1') =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[`/projetos/p1/post-production${busca}`]}>
        <Routes>
          <Route path="/projetos/:id/post-production" element={<ScenesPostProductionPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
const TITULO = 'Não consegui abrir a Pós';

beforeEach(() => {
  h.erros = [];
  h.avisos = [];
  h.abriu = false;
  h.corte = certa(CORTE);
  h.cortes = certa([CORTE]);
});

describe('D-1297 · a Pós com o backend fora', () => {
  it.each([
    ['com o corte na URL', '?corte=c1', caida],
    ['sem corte na URL', '', parada],
  ])('%s: avisa em vez de carregar para sempre, e tentar refaz o que falhou', (_caso, busca, doCorte) => {
    h.corte = doCorte();
    h.cortes = caida();
    const html = montar(busca);
    esperarEstadoDeErro(html, h.erros as EstadoDeErroProps[], TITULO).aoTentar?.();
    expect((h.cortes as Consulta).refetch).toHaveBeenCalledTimes(1);
    expect((h.corte as Consulta).refetch).toHaveBeenCalledTimes(doCorte === caida ? 1 : 0);
    expect(html).not.toContain('Carregando cenas');
    expect(html).not.toContain('nao tem cortes');
  });

  it('enquanto a resposta não vem, continua carregando', () => {
    h.corte = { ...parada(), isLoading: true };
    expect(montar()).toContain('Carregando cenas');
    expect(h.erros).toEqual([]);
  });

  it('uma releitura que falha com o corte já na tela não fecha o trabalho em andamento', () => {
    h.corte = caida(CORTE);
    h.cortes = caida([CORTE]);
    montar();
    expect(h.abriu).toBe(true);
    expect(h.erros).toEqual([]);
  });

  it('o render que não sai do lugar avisa com a mesma frase, sem ponto dobrado', () => {
    montar();
    h.render!.aoFalharAoIniciar(quedaDeRede());
    expect(h.avisos).toEqual([`Não consegui iniciar o render: ${SEM_BACKEND}`]);
  });
});
