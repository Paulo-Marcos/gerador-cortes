import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';

// D-1202 (DIRECAO §8.2) · Análises não tem filtro de período. O que ela deixava fora da URL
// era a aba (`?aba=`) e, em "Proposta × Final", a live escolhida (`?live=`).

const h = vi.hoisted(() => ({
  url: '',
  gravacoes: [] as [string, unknown][],
  abas: null as null | { value?: string; onValueChange?: (aba: string) => void },
  select: null as null | { value?: string; onValueChange: (id: string) => void },
  telemetriaDe: [] as (string | null)[],
}));

vi.mock('react-router-dom', async (original) => ({
  ...(await original<typeof import('react-router-dom')>()),
  useSearchParams: () => [
    new URLSearchParams(h.url),
    (proximo: URLSearchParams, opcoes: unknown) => h.gravacoes.push([proximo.toString(), opcoes]),
  ],
}));
vi.mock('@/components/ui/tabs', () => ({
  Tabs: (props: { value?: string; onValueChange?: (aba: string) => void; children: ReactNode }) => {
    h.abas = props;
    return <div>{props.children}</div>;
  },
  TabsList: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  TabsTrigger: ({ children }: { children: ReactNode }) => <span>{children}</span>,
  TabsContent: ({ value, children }: { value: string; children: ReactNode }) =>
    h.abas?.value === value ? <div>{children}</div> : null,
}));
vi.mock('@/components/ui/select', () => ({
  Select: (props: { value?: string; onValueChange: (id: string) => void }) => {
    h.select = props;
    return null;
  },
}));
vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));
vi.mock('../useAnalises', () => ({
  useYoutubeStatsStatus: () => ({ data: undefined, isLoading: false }),
  useProjetosAnalises: () => ({ data: [{ id: 'p9', titulo_live: 'Live 9' }], isLoading: false }),
  useTelemetriaCortes: (id: string | null) => {
    h.telemetriaDe.push(id);
    return { data: undefined, isLoading: Boolean(id), isError: false };
  },
}));
vi.mock('../useLlmCalls', () => ({ useLlmCalls: () => ({ data: undefined }) }));
vi.mock('../YoutubeDesempenhoTab', () => ({ YoutubeDesempenhoTab: () => <p>aba do youtube</p> }));
vi.mock('../LlmCallsTab', () => ({ LlmCallsTab: () => <p>aba das chamadas</p> }));

import { AnalisesPage } from '../AnalisesPage';

function abrir(url: string) {
  h.url = url;
  h.abas = null;
  h.select = null;
  h.telemetriaDe = [];
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <AnalisesPage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  h.gravacoes = [];
});

describe('D-1202 · a aba das Análises na URL', () => {
  it('sem parâmetro (ou com aba que não existe) abre em Proposta × Final', () => {
    abrir('');
    expect(h.abas?.value).toBe('proposta-final');
    abrir('aba=inventada');
    expect(h.abas?.value).toBe('proposta-final');
  });

  it('o link colado abre direto na aba pedida', () => {
    expect(abrir('aba=youtube')).toContain('aba do youtube');
    expect(abrir('aba=llm-calls')).toContain('aba das chamadas');
  });

  it('trocar de aba é passo do histórico, e a aba padrão tira o parâmetro', () => {
    abrir('');
    h.abas?.onValueChange?.('youtube');
    abrir('aba=youtube');
    h.abas?.onValueChange?.('proposta-final');
    expect(h.gravacoes).toEqual([
      ['aba=youtube', { replace: false, flushSync: false }],
      ['', { replace: false, flushSync: false }],
    ]);
  });

  it('trocar de aba não esquece a live escolhida', () => {
    abrir('live=p9');
    h.abas?.onValueChange?.('youtube');
    expect(h.gravacoes.map(([url]) => url)).toEqual(['live=p9&aba=youtube']);
  });
});

describe('D-1202 · a live de "Proposta × Final" na URL', () => {
  it('sem parâmetro nenhuma live está escolhida', () => {
    const html = abrir('');
    expect(h.select?.value).toBeUndefined();
    expect(h.telemetriaDe).toEqual([null]);
    expect(html).toContain('Escolha uma live para comparar');
  });

  it('o link colado abre com a live escolhida e já a carregar', () => {
    const html = abrir('live=p9');
    expect(h.select?.value).toBe('p9');
    expect(h.telemetriaDe).toEqual(['p9']);
    expect(html).toContain('Carregando a telemetria da live…');
  });

  it('escolher a live grava na URL como passo do histórico, sem flushSync (a lista do Radix chama de dentro do React)', () => {
    abrir('');
    h.select?.onValueChange('p9');
    expect(h.gravacoes).toEqual([['live=p9', { replace: false, flushSync: false }]]);
  });
});
