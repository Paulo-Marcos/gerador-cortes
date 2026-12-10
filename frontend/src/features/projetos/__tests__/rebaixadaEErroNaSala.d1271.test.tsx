import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import type { Projeto } from '@/types/models';
import BibliotecaPage from '../BibliotecaPage';
import { estadoDaCasa } from '../regrasDaBiblioteca';
import { projeto } from './fixtures/projetoDaSala';

// D-1271 (P4 e P5 do Paulo): a live limpa que ele mandou baixar de novo volta à sala já no
// pedido, e a que falhou aparece mesmo antiga. D-1282: a sala saiu; ficam a frase do estado
// da casa e a live com erro na grade.

const h = vi.hoisted(() => ({ projetos: [] as unknown[] }));

vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: () => undefined,
}));
vi.mock('../useProjetos', async (original) => ({
  ...(await original<typeof import('../useProjetos')>()),
  useProjetos: () => ({ data: h.projetos, isLoading: false, isError: false, error: null, refetch: vi.fn() }),
}));

function abrir(projetos: Projeto[]) {
  h.projetos = projetos;
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>
          <BibliotecaPage />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

const cartoes = (html: string) => [...html.matchAll(/role="article" aria-label="([^"]*)"/g)].map((m) => m[1]);

const limpa = { arquivos_limpos: true, total_cortes: 3, total_aprovados: 2 };

describe('a live limpa que está sendo baixada de novo (P4 do Paulo)', () => {
  const rebaixando = projeto({ id: 'volta', titulo_live: 'Volta', data_live: '20250101', ...limpa, rebaixando_video: true });

  it('conta na frase da casa', () => {
    expect(estadoDaCasa([rebaixando])).toBe('1 live espera você.');
  });
});

describe('a live com erro (P5 do Paulo)', () => {
  const erro = projeto({ id: 'erro', titulo_live: 'Falhou', data_live: '20250101', criado_em: '2025-01-01T10:00:00', status: 'erro' });
  const outras = Array.from({ length: 9 }, (_, i) =>
    projeto({ id: `o${i}`, criado_em: '2026-11-30T10:00:00', total_cortes: 3, total_aprovados: 1 }),
  );

  it('antiga, aparece na grade e diz o que fazer', () => {
    const html = abrir([...outras, erro]);
    expect(cartoes(html)).toContain('Falhou');
    expect(html).toContain('Ver o que falhou');
  });
});
