import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import type { PassagemComOrigem } from '@/features/editor/api/temas';
import { CartaoDaPassagem } from '../CartaoDaPassagem';

// RN-60: a passagem diz o título da live de onde veio, mesmo com a live fora do app.

vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: vi.fn() }) }));

const origem = (campos: Partial<PassagemComOrigem>) => {
  const passagem: PassagemComOrigem = {
    id: 'a', tema: 'Platão', tema_id: 't1', inicio_seg: 60, fim_seg: 90, fala: '', anotacao: '',
    url_da_live: 'https://www.youtube.com/watch?v=abcdefghijk', data_da_live: '20261020', ...campos,
  };
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <CartaoDaPassagem passagem={passagem} tirando={false} onTirar={() => {}} />
    </QueryClientProvider>,
  ).replace(/<[^>]+>/g, '');
};

it('mostra o título e a data', () => {
  expect(origem({ titulo_da_live: 'A caverna ao vivo' })).toContain('A caverna ao vivo · 20/10/2026 · 00:01:00');
});

it('com título e sem data, mostra só o título', () => {
  expect(origem({ titulo_da_live: 'A caverna ao vivo', data_da_live: '' })).toContain('A caverna ao vivo · 00:01:00');
});

it('sem título, continua como antes', () => {
  expect(origem({})).toContain('Live de 20/10/2026 · 00:01:00');
  expect(origem({ data_da_live: '' })).toContain('Live sem data · 00:01:00');
});
