import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import type { OverflowMenuItem } from '@/components/ui/overflow-menu';
import { ToastProvider } from '@/components/ui/toaster';
import { ProjetoCardAp } from '../ProjetoCardAp';
import { projeto } from './fixtures/projetoDaSala';

// RN-15: antes de apagar, o operador lê que o que guardou para um tema não se perde.

vi.mock('@/components/ui/overflow-menu', () => ({
  OverflowMenu: ({ items }: { items: OverflowMenuItem[] }) =>
    items.map((i) => <button key={i.label} type="button" onClick={i.onClick}>{i.label}</button>),
}));
vi.mock('@/components/ui/confirm-dialog', async (original) => ({
  ...(await original<typeof import('@/components/ui/confirm-dialog')>()),
  ConfirmDialog: ({ pedido }: { pedido: { descricao?: string } | null }) => <p>{pedido?.descricao}</p>,
}));

it('a confirmação do Limpar diz que o guardado para um tema fica com o vídeo', async () => {
  const tela = montarComElementos(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider><MemoryRouter><ProjetoCardAp projeto={projeto({ status: 'analisado' })} /></MemoryRouter></ToastProvider>
    </QueryClientProvider>,
  );
  await assentar();
  await tela.disparar(tela.botao('Limpar a mídia pesada'), 'onClick');
  expect(tela.texto()).toContain('O que você guardou para um tema fica com uma cópia do vídeo.');
  await tela.limpar();
});
