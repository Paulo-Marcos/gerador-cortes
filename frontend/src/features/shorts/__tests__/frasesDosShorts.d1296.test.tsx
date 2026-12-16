import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { FireComBruto } from '../shortsApi';

// D-1296 · Duas frases prontas contrariavam a própria tela: "2 fire com bruto" sobre duas linhas
// SEM BRUTO, e "Todo short renderizado já está no YouTube…" num canal que nunca teve um short.

const h = vi.hoisted(() => ({ fires: [] as unknown[], subs: [] as string[] }));

vi.mock('@/upgrade/UpgradeChrome', () => ({
  useDefinirChrome: (chrome: { sub: string }) => h.subs.push(chrome.sub),
}));
const chegou = (data: unknown) => ({ isLoading: false, isError: false, data, error: null, refetch: vi.fn() });
vi.mock('../useFires', async (original) => ({
  ...(await original<typeof import('../useFires')>()),
  useFires: () => chegou({ fires: h.fires }),
  useAndamentoDasLives: () => ({ data: undefined }),
}));
vi.mock('../useShortsProntos', () => ({ PRONTOS_KEY: ['p'], useShortsProntos: () => chegou({ shorts: [] }) }));
vi.mock('../useLotePublicacao', async (original) => ({
  ...(await original<typeof import('../useLotePublicacao')>()),
  useLoteAtual: () => ({ data: undefined }),
}));
vi.mock('../PublicarEmLoteModal', () => ({ PublicarEmLoteModal: () => null }));
vi.mock('../LinhaDoFire', async (original) => ({
  ...(await original<typeof import('../LinhaDoFire')>()),
  LinhaDoFire: () => null,
}));
vi.mock('../FaixaDaLive', () => ({ FaixaDaLive: () => null }));

import ShortsPage from '../ShortsPage';
import ShortsProntosPage from '../ShortsProntosPage';

const fire = (corte_id: string, tem_bruto: boolean) =>
  ({
    corte_id,
    titulo: corte_id,
    projeto_id: 'p1',
    projeto_titulo: 'Live',
    tem_bruto,
    live_em_disco: true,
    finalizado_em: null,
    shorts: { total: 0, proposto: 0, aprovado: 0, rejeitado: 0, renderizado: 0 },
  }) as unknown as FireComBruto;

const montar = (no: React.ReactNode) =>
  renderToStaticMarkup(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>{no}</QueryClientProvider>
    </MemoryRouter>,
  );

beforeEach(() => {
  h.fires = [];
  h.subs = [];
});

describe('o resumo dos Shorts', () => {
  it('conta como "com bruto" só o fire que tem o bruto', () => {
    h.fires = [fire('a', true), fire('b', false), fire('c', false)];
    montar(<ShortsPage />);
    expect(h.subs.at(-1)).toBe('1 fire com bruto · 0 com short pronto');
  });

  it('com todos sem bruto, diz zero', () => {
    h.fires = [fire('a', false), fire('b', false)];
    montar(<ShortsPage />);
    expect(h.subs.at(-1)).toBe('0 fire com bruto · 0 com short pronto');
  });
});

describe('o vazio de Prontos', () => {
  it('não afirma que houve short nem que ele subiu: diz só que nenhum espera', () => {
    const html = montar(<ShortsProntosPage />);
    expect(html).toContain('Nada esperando publicação');
    expect(html).not.toContain('já está no YouTube');
    expect(html).toContain('Nenhum short renderizado está faltando no YouTube, no TikTok ou no Instagram.');
  });
});
