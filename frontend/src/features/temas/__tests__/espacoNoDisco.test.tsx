import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { ToastProvider } from '@/components/ui/toaster';
import { TemasPage } from '../TemasPage';

// RN-15: o total que os vídeos guardados ocupam chega ao cabeçalho da página.

const h = vi.hoisted(() => ({ chrome: vi.fn(), listar: vi.fn() }));
vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: h.chrome }));
// O Select do Radix mede o DOM, que aqui não existe.
vi.mock('@/components/ui/select', () => ({ Select: () => null }));
vi.mock('@/features/editor/api/temas', () => ({ temasApi: { listarGuardadas: h.listar } }));

it('o cabeçalho diz quanto os vídeos guardados ocupam', async () => {
  h.listar.mockResolvedValue({
    espaco_dos_videos_mb: 1500,
    passagens: [
      { id: 'a', tema: 'Platão', tema_id: 't1', inicio_seg: 1, fim_seg: 2, fala: '', anotacao: '', url_da_live: 'https://www.youtube.com/watch?v=abcdefghijk', data_da_live: '' },
    ],
  });
  const tela = montarComElementos(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider><MemoryRouter><TemasPage /></MemoryRouter></ToastProvider>
    </QueryClientProvider>,
  );
  await assentar();
  await assentar();
  expect(h.chrome.mock.lastCall?.[0]).toEqual({ sub: '1 passagem guardada em 1 tema · 1,5 GB de vídeo no disco' });
  await tela.limpar();
});
