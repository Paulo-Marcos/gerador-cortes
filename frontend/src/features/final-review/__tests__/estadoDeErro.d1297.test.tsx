import { createElement, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EstadoDeErroProps } from '@/components/ui/estado-de-erro';
import { TooltipProvider } from '@/components/ui/tooltip';
import { SEM_BACKEND, esperarEstadoDeErro, quedaDeRede } from '@/shared/qualidade/__tests__/estadoDeErroNaTela';

// D-1297: a Revisão mostrava "Failed to fetch"; aberta sem corte na URL, dizia que o projeto
// não tem cortes — quando o que ela não tinha era resposta.

const h = vi.hoisted(() => ({
  erros: [] as unknown[],
  avisos: [] as string[],
  bancada: null as { onAprovar: () => void } | null,
  corte: null as unknown,
  refetch: null as unknown as () => void,
}));
const consulta = (data: unknown) => ({
  isLoading: false, isError: h.corte === null, error: h.corte === null ? quedaDeRede() : null, data, refetch: h.refetch,
});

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
  useExportStatus: () => consulta(h.corte ? { cortes: [] } : undefined),
  useAbrirPasta: () => ({ mutate: () => undefined, isPending: false }),
}));
vi.mock('@/features/editor/useRender', () => ({ useRenderFinal: () => undefined }));
vi.mock('@/features/editor/useCortes', () => ({
  useCorte: () => consulta(h.corte ?? undefined),
  useCortesProjeto: () => consulta(h.corte ? [h.corte] : undefined),
  useAtualizarCorte: () => ({ mutateAsync: () => Promise.reject(quedaDeRede()), isPending: false }),
  useToggleFire: () => ({ mutate: () => undefined, isPending: false }),
}));
vi.mock('@/features/editor/fase2/SceneTimeline', () => ({ SceneTimeline: () => null }));
vi.mock('@/features/metadata/MetadataModal', () => ({ MetadataModal: () => null }));
vi.mock('../ApoioDaRevisao', () => ({ ApoioDaRevisao: () => null }));
vi.mock('@/features/editor/BancadaChrome', () => ({
  BancadaChrome: (props: { onAprovar: () => void; children?: ReactNode }) => {
    h.bancada = props;
    return null;
  },
}));

const { FinalReviewPage } = await import('../FinalReviewPage');

const montar = (busca: string) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <TooltipProvider>
        <MemoryRouter initialEntries={[`/projetos/p1/final-review${busca}`]}>
          <Routes>
            <Route path="/projetos/:id/final-review" element={<FinalReviewPage />} />
          </Routes>
        </MemoryRouter>
      </TooltipProvider>
    </QueryClientProvider>,
  );

beforeEach(() => {
  h.erros = [];
  h.avisos = [];
  h.bancada = null;
  h.corte = null;
  h.refetch = vi.fn();
});

describe('D-1297 · a Revisão com o backend fora', () => {
  it.each([
    ['com o corte na URL', '?corte=c1'],
    ['sem corte na URL', ''],
  ])('%s: a frase do app, e tentar refaz as três consultas', (_caso, busca) => {
    const html = montar(busca);
    esperarEstadoDeErro(html, h.erros as EstadoDeErroProps[], 'Erro ao carregar revisão final').aoTentar?.();
    expect(h.refetch).toHaveBeenCalledTimes(3);
    expect(html).not.toContain('ainda não tem cortes');
  });

  it('aprovar sem backend avisa com a mesma frase', async () => {
    h.corte = { id: 'c1', numero: 1, status: 'proposto', inicio_seg: 0, fim_seg: 10, desvios: [] };
    montar('?corte=c1');
    h.bancada!.onAprovar();
    await vi.waitFor(() => expect(h.avisos).toEqual([SEM_BACKEND]));
  });
});
