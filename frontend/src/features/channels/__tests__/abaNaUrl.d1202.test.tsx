import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';

// D-1202 (DIRECAO §8.2) · Configurações: a aba "Canal ativo / Aplicação" mora em `?aba=`.

const h = vi.hoisted(() => ({
  url: '',
  gravacoes: [] as [string, unknown][],
  abas: null as null | { value?: string; onValueChange?: (aba: string) => void },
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
}));
vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));

import { ChannelsPage } from '../ChannelsPage';

function abrir(url: string) {
  h.url = url;
  const qc = new QueryClient();
  qc.setQueryData(['canais'], { canais: [], ativo: '' });
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <ChannelsPage />
      </ToastProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  h.gravacoes = [];
  h.abas = null;
});

describe('D-1202 · a aba das Configurações na URL', () => {
  it('sem parâmetro abre no Canal ativo; com ?aba=aplicacao, na Aplicação', () => {
    abrir('');
    expect(h.abas?.value).toBe('canal');
    const aplicacao = abrir('aba=aplicacao');
    expect(h.abas?.value).toBe('aplicacao');
    expect(aplicacao).toContain('Configurações globais');
  });

  it('trocar para Aplicação grava na URL como passo do histórico (o voltar desfaz)', () => {
    abrir('');
    h.abas?.onValueChange?.('aplicacao');
    expect(h.gravacoes).toEqual([['aba=aplicacao', { replace: false, flushSync: false }]]);
  });

  it('voltar para o Canal ativo, que é o padrão, tira o parâmetro', () => {
    abrir('aba=aplicacao');
    h.abas?.onValueChange?.('canal');
    expect(h.gravacoes.map(([url]) => url)).toEqual(['']);
  });
});
