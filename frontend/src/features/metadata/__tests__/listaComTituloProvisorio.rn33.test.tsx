import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { expect, it, vi } from 'vitest';
import type { MetadadoCorte } from '@/types/models';
import { COR_DO_SELO } from '@/upgrade/SeloDeEstado';
import type { Chrome } from '@/upgrade/UpgradeChrome';
import { metadataKey } from '../useMetadataCard';

// RN-33: a lista de Metadados contava como "com título" o corte que só tem o nome provisório.

const h = vi.hoisted(() => ({
  cortes: [] as unknown[],
  status: [] as unknown[],
  chrome: undefined as unknown,
}));

vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: (chrome: unknown) => {
    h.chrome = chrome;
  },
}));
vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<typeof import('@/features/editor/useCortes')>()),
  useCortesProjeto: () => ({ data: h.cortes, isLoading: false, isError: false, error: null, refetch: vi.fn() }),
}));
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', async (original) => ({
  ...(await original<typeof import('@/features/projeto-detalhe/useProjetoDetalhe')>()),
  useProjeto: () => ({ data: { id: 'p1', titulo_live: 'Live', youtube_url: '' } }),
  useExportStatus: () => ({ data: { cortes: h.status } }),
}));
vi.mock('@/features/channels/useChannels', () => ({ useCanais: () => ({ data: { canais: [] } }) }));
vi.mock('@/features/projeto-detalhe/PublicarMassaModal', () => ({ PublicarMassaModal: () => null }));
vi.mock('../MetadataCard', () => ({ MetadataCard: () => null }));

const { MetadataPage } = await import('../MetadataPage');

it('o corte só com o nome provisório não conta como "com título"', () => {
  h.cortes = [1, 2].map((numero) => ({
    id: `c${numero}`, projeto_id: 'p1', numero, status: 'aprovado', titulo_proposto: 'Corte manual #1', inicio_hms: '00:00:00',
  }));
  const qc = new QueryClient();
  const ler = (id: string, extra: Partial<MetadadoCorte>) => qc.setQueryData(metadataKey(id), { corte_id: id, ...extra });
  ler('c1', { titulo_youtube: '🔥 Corte manual #1', titulo_provisorio: true });
  ler('c2', { titulo_youtube: 'A conta dos juros', titulo_provisorio: false });

  renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/projetos/p1/metadados?corte=c1']}>
        <Routes>
          <Route path="/projetos/:id/metadados" element={<MetadataPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

  const { itens, resumo } = (h.chrome as Chrome).lista!;
  expect(itens.map((item) => item.dot)).toEqual([COR_DO_SELO.aviso.cor, COR_DO_SELO.ok.cor]);
  expect(resumo).toBe('1 com título');
});
