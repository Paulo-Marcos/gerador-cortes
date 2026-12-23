import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';

// D-1338: a seção do ritmo é testada sozinha em `ritmoDasCenas.d1338`; aqui, que ela está na
// página. Sem isto ela some da tela com todos os testes verdes.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/components/ui/tabs', () => {
  const Miolo = ({ children }: { children: ReactNode }) => <div>{children}</div>;
  return { Tabs: Miolo, TabsList: Miolo, TabsTrigger: Miolo };
});
vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));
vi.mock('@/upgrade/AparenciaDaCasca', () => ({ AparenciaDaCasca: () => null }));
vi.mock('@/features/settings', () => ({ AppSettingsControls: () => null, ModelosDeIa: () => null, NomeDoOperador: () => null }));
vi.mock('../ChannelThemeSection', () => ({ ChannelThemeSection: () => null }));
vi.mock('../EdicaoDoPalco', () => ({ PalcoComponentesSection: () => null }));
vi.mock('@/features/capa-chatgpt/CapaChatgptSection', () => ({ CapaChatgptSection: () => null }));
vi.mock('@/features/capa-chatgpt/EstiloDaCapaSection', () => ({ EstiloDaCapaSection: () => null }));

import { ChannelsPage } from '../ChannelsPage';

beforeEach(() => {
  vi.stubGlobal('addEventListener', () => undefined);
  vi.stubGlobal('removeEventListener', () => undefined);
});
afterEach(() => vi.unstubAllGlobals());

it('a aba do canal traz o tempo de leitura das cenas', async () => {
  const cliente = new QueryClient();
  cliente.setQueryData(['canais'], { canais: [], ativo: '' });
  const roteador = createMemoryRouter([{ path: '/canais', element: <ChannelsPage /> }], { initialEntries: ['/canais'] });
  const tela = montarComElementos(
    <QueryClientProvider client={cliente}>
      <ToastProvider>
        <RouterProvider router={roteador} />
      </ToastProvider>
    </QueryClientProvider>,
  );
  await assentar();
  expect(tela.texto()).toContain('Tempo de leitura das cenas');
  await tela.limpar();
  roteador.dispose();
});
