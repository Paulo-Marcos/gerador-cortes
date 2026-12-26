import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import type { Corte, MetadadoCorte } from '@/types/models';
import { metadataKey } from '../useMetadataCard';

// RN-71: em Metadados, o aviso fala da descrição do corte aberto, e só dela.

const corte = (id: string, numero: number) =>
  ({ id, projeto_id: 'p1', numero, status: 'aprovado', titulo_proposto: `Corte ${numero}`, inicio_hms: '00:00:00' }) as unknown as Corte;

vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: () => undefined,
}));
vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<typeof import('@/features/editor/useCortes')>()),
  useCortesProjeto: () => ({ data: [corte('c1', 1), corte('c2', 2)], isLoading: false, isError: false, error: null, refetch: vi.fn() }),
}));
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', async (original) => ({
  ...(await original<typeof import('@/features/projeto-detalhe/useProjetoDetalhe')>()),
  useProjeto: () => ({ data: { id: 'p1', titulo_live: 'Tema', youtube_url: '', video_montado: { tema_id: 't1', sem_correcao: [] } } }),
  useExportStatus: () => ({ data: undefined }),
}));
vi.mock('@/features/channels/useChannels', () => ({ useCanais: () => ({ data: { canais: [] } }) }));
vi.mock('@/features/projeto-detalhe/PublicarMassaModal', () => ({ PublicarMassaModal: () => null }));
vi.mock('../MetadataCard', () => ({ MetadataCard: () => null }));

const { MetadataPage } = await import('../MetadataPage');

function abrir(aberto: string) {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  const gravar = (corte_id: string, lives_sem_credito: string[]) =>
    client.setQueryData(metadataKey(corte_id), { corte_id, lives_sem_credito } as MetadadoCorte);
  gravar('c1', ['Platão']);
  gravar('c2', []);
  return renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/projetos/p1/metadados?corte=${aberto}`]}>
        <Routes>
          <Route path="/projetos/:id/metadados" element={<MetadataPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('o crédito das lives em Metadados', () => {
  it('nomeia a live que falta na descrição do corte aberto', () => {
    expect(abrir('c1')).toContain('Falta na descrição o link de: Platão.');
  });

  it('com o corte aberto todo creditado, o aviso some', () => {
    expect(abrir('c2')).not.toContain('aviso-do-video-montado');
  });
});
