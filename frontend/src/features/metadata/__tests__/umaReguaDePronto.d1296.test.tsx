import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Corte, StatusExportCorte } from '@/types/models';
import { ActionBar } from '@/upgrade/ActionBar';
import type { Chrome } from '@/upgrade/UpgradeChrome';

// D-1296 · A barra dizia "3 de 3 prontos para o YouTube" ao lado de "Nada pronto para publicar":
// a esquerda media só o título, o botão mede vídeo, título e capa. Agora "pronto" é um só.

const h = vi.hoisted(() => ({ cortes: [] as unknown[], status: undefined as unknown[] | undefined, chrome: undefined as unknown }));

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
  useExportStatus: () => ({ data: h.status && { cortes: h.status } }),
}));
vi.mock('@/features/channels/useChannels', () => ({ useCanais: () => ({ data: { canais: [] } }) }));
vi.mock('@/features/projeto-detalhe/PublicarMassaModal', () => ({ PublicarMassaModal: () => null }));
vi.mock('../MetadataCard', () => ({ MetadataCard: () => null }));

const { MetadataPage } = await import('../MetadataPage');

afterEach(() => {
  h.cortes = [];
  h.status = undefined;
  h.chrome = undefined;
});

const corte = (id: string, numero: number) =>
  ({ id, projeto_id: 'p1', numero, status: 'aprovado', titulo_proposto: `Corte ${numero}`, inicio_hms: '00:00:00' }) as unknown as Corte;

const comTitulo = (corteId: string, extra: Partial<StatusExportCorte> = {}) =>
  ({
    corte_id: corteId,
    metadados_completos: true,
    thumbnail_pronta: false,
    thumbnail_path: null,
    pronto_publicar: false,
    youtube_url_publicado: '',
    ...extra,
  }) as StatusExportCorte;
const pronto = { thumbnail_pronta: true, pronto_publicar: true };

function abrir(status: StatusExportCorte[] | undefined) {
  h.cortes = [corte('c1', 1), corte('c2', 2), corte('c3', 3)];
  h.status = status;
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/projetos/p1/metadados?corte=c1']}>
        <Routes>
          <Route path="/projetos/:id/metadados" element={<MetadataPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const chrome = h.chrome as Chrome;
  const html = renderToStaticMarkup(<ActionBar barra={chrome.barra!} />);
  return { chrome, html, barra: html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ') };
}

describe('"pronto" quer dizer a mesma coisa nos dois lados da barra', () => {
  it('com título e sem vídeo nem capa, nenhum está pronto: o caso da auditoria', () => {
    const { barra } = abrir([comTitulo('c1'), comTitulo('c2'), comTitulo('c3')]);
    expect(barra).toContain('0 de 3 prontos para o YouTube');
    expect(barra).toContain('Nada pronto para publicar');
  });

  it('o número da esquerda é o do botão', () => {
    const { barra, html } = abrir([comTitulo('c1', pronto), comTitulo('c2', pronto), comTitulo('c3')]);
    expect(barra).toContain('2 de 3 prontos para o YouTube');
    expect(barra).toContain('Publicar 2 cortes');
    expect(html).toMatch(/aria-valuenow="67"/);
  });

  it('o que já subiu sai das duas contas', () => {
    const noAr = { ...pronto, youtube_url_publicado: 'https://youtu.be/x' };
    const { barra } = abrir([comTitulo('c1', noAr), comTitulo('c2', pronto), comTitulo('c3')]);
    expect(barra).toContain('1 de 2 prontos para o YouTube');
    expect(barra).toContain('Publicar 1 corte');
  });

  it('com todos no ar, diz isso em vez de "0 de 0 prontos"', () => {
    const noAr = { ...pronto, youtube_url_publicado: 'https://youtu.be/x' };
    const { barra } = abrir([comTitulo('c1', noAr), comTitulo('c2', noAr), comTitulo('c3', noAr)]);
    expect(barra).toContain('Todos já estão no YouTube');
    expect(barra).not.toMatch(/\d de \d/);
  });

  it('antes de o status chegar, não afirma quantos estão prontos', () => {
    expect(abrir(undefined).barra).not.toContain('prontos para o YouTube');
  });
});

describe('o que mede só o título diz "com título"', () => {
  it('no subtítulo e na coluna dos cortes', () => {
    const { chrome } = abrir([comTitulo('c1'), comTitulo('c2'), comTitulo('c3', { metadados_completos: false })]);
    expect(chrome.sub).toBe('2 de 3 cortes com título · 0 capas');
    expect(chrome.lista?.cabecalho?.sub).toBe('3 cortes · 2 com título');
    expect(chrome.lista?.resumo).toBe('2 com título');
  });
});
