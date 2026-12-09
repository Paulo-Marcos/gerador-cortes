import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import BibliotecaPage from '../BibliotecaPage';
import { projeto } from './fixtures/projetoDaSala';

// D-1282 (decisão do Paulo, 09/12/2026): o padrão "Não limpos" é só o que dá para mexer agora.
// A segunda visão — as lives que ainda pedem algo mas já não têm o vídeo no disco — fica num
// chip que ele liga quando for o caso.

const h = vi.hoisted(() => ({ projetos: [] as unknown[] }));

vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: () => undefined,
}));
vi.mock('../useProjetos', async (original) => ({
  ...(await original<typeof import('../useProjetos')>()),
  useProjetos: () => ({ data: h.projetos, isLoading: false, isError: false, error: null, refetch: vi.fn() }),
}));

const NO_AR = { total_cortes: 2, total_publicados: 2 };
const LIVES = [
  projeto({ id: 'viva', titulo_live: 'Live viva', total_cortes: 3, total_aprovados: 1 }),
  projeto({ id: 'limpa', titulo_live: 'Live limpa', ...NO_AR, arquivos_limpos: true }),
  projeto({ id: 'fire', titulo_live: 'Live com Fire', ...NO_AR, arquivos_limpos: true, fires_pendentes: 1 }),
  projeto({ id: 'rebaixa', titulo_live: 'Live rebaixando', ...NO_AR, arquivos_limpos: true, rebaixando_video: true }),
];

function abrir(rota: string) {
  h.projetos = LIVES;
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter initialEntries={[rota]}>
          <BibliotecaPage />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

const pressionado = (html: string) => /aria-pressed="true"[^>]*>(?:<[^>]*>)*([^<]+)/.exec(html)?.[1];

describe('D-1282 · "Limpos com pendência" é a visão que se liga à parte', () => {
  it('no padrão, só fica na grade o que dá para mexer agora', () => {
    const html = abrir('/projetos');
    expect(pressionado(html)).toBe('Não limpos');
    expect(html).toContain('Live viva');
    expect(html).not.toContain('Live com Fire');
    expect(html).not.toContain('Live rebaixando');
  });

  it('o chip existe com a contagem das limpas que ainda pedem algo', () => {
    expect(abrir('/projetos')).toMatch(/Limpos com pendência(?:<[^>]*>)*2</);
  });

  it('ligado, mostra a limpa com Fire pendente e a que está rebaixando, e só elas', () => {
    const html = abrir('/projetos?filtro=limpos_com_pendencia');
    expect(pressionado(html)).toBe('Limpos com pendência');
    expect(html).toContain('Live com Fire');
    expect(html).toContain('Live rebaixando');
    expect(html).not.toContain('Live limpa');
    expect(html).not.toContain('Live viva');
  });
});
