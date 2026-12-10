import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { Chip } from '@/components/ui/chip';
import { ToastProvider } from '@/components/ui/toaster';
import { abrirTela, dosTipo, textoDe, type Props } from '@/features/editor/__tests__/telaSemDom';
import type { Projeto } from '@/types/models';
import BibliotecaPage from '../BibliotecaPage';
import { PREFERENCIA_BIBLIOTECA_KEY } from '../bibliotecaFiltros';
import { ListaCompleta } from '../ListaCompleta';
import { projeto } from './fixtures/projetoDaSala';

// D-1282 (decisões do Paulo, 09/12/2026): a Biblioteca abre direto na grade de todas as
// lives — a sala de entrada saiu — e, sem preferência salva, no filtro "Não limpos".

const h = vi.hoisted(() => ({ projetos: [] as unknown[] }));

vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: () => undefined,
}));
vi.mock('../useProjetos', async (original) => ({
  ...(await original<typeof import('../useProjetos')>()),
  useProjetos: () => ({ data: h.projetos, isLoading: false, isError: false, error: null, refetch: vi.fn() }),
}));

const LIVES = [
  projeto({ id: 'viva', titulo_live: 'Live viva', total_cortes: 3, total_aprovados: 1 }),
  projeto({ id: 'limpa', titulo_live: 'Live limpa', total_cortes: 2, total_publicados: 2, arquivos_limpos: true }),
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

describe('D-1282 · a Biblioteca abre na grade', () => {
  it('sem parâmetro, é a grade de todas as lives: sem a sala e sem "Voltar à sala"', () => {
    const html = abrir('/projetos');
    expect(html).toContain('aria-label="Todas as lives"');
    expect(html).toContain('Buscar pelo título da live');
    expect(html).not.toContain('Voltar à sala');
    expect(html).not.toContain('Continue de onde parou');
    expect(html).not.toContain('Ver as 2 lives');
  });

  it('o antigo `?ver=todas` não muda nada: a grade é a única visão', () => {
    expect(abrir('/projetos?ver=todas')).toBe(abrir('/projetos'));
  });
});

describe('D-1282 · sem preferência salva, abre em "Não limpos"', () => {
  it('o chip marcado é "Não limpos" e a live limpa fica fora da grade', () => {
    const html = abrir('/projetos');
    expect(pressionado(html)).toBe('Não limpos');
    expect(html).toContain('Live viva');
    expect(html).not.toContain('Live limpa');
  });

  it('com o filtro na URL, a URL manda (D-1237)', () => {
    const html = abrir('/projetos?filtro=todos');
    expect(pressionado(html)).toBe('Todos');
    expect(html).toContain('Live limpa');
  });

  let limpar: () => Promise<void> = async () => undefined;
  afterEach(async () => {
    await limpar();
    limpar = async () => undefined;
  });

  it('com preferência salva, a preferência vence o padrão (D-610)', async () => {
    const guardado = { [PREFERENCIA_BIBLIOTECA_KEY]: JSON.stringify({ filtro: 'todos', ordem: 'recentes' }) };
    const tela = await abrirTela('/projetos', () => ListaCompleta({ projetos: LIVES as Projeto[] }), { guardado });
    limpar = tela.limpar;
    const chips = dosTipo(tela.arvore(), Chip).map((e) => e.props as Props & { pressionado: boolean });
    expect(textoDe(chips.find((c) => c.pressionado)!.children)).toBe('Todos');
  });
});
