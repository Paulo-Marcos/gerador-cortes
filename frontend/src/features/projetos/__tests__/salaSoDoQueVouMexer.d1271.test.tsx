import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import type { Projeto } from '@/types/models';
import type { Chrome } from '@/upgrade/UpgradeChrome';
import BibliotecaPage from '../BibliotecaPage';
import { proximoPasso } from '../proximoPasso';
import { estadoDaCasa } from '../regrasDaBiblioteca';
import { projeto } from './fixtures/projetoDaSala';

// D-1271: na sala, só as lives em que o operador vai mexer. A limpa sem Fire pendente
// fica na lista completa. D-1282: a sala saiu; ficam a frase do estado da casa, a grade e
// o próximo passo do cartão.

const h = vi.hoisted(() => ({ projetos: [] as unknown[], chrome: {} as unknown }));

vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: (chrome: Chrome) => {
    h.chrome = chrome;
  },
}));
vi.mock('../useProjetos', async (original) => ({
  ...(await original<typeof import('../useProjetos')>()),
  useProjetos: () => ({ data: h.projetos, isLoading: false, isError: false, error: null, refetch: vi.fn() }),
}));

function abrir(projetos: Projeto[], rota = '/') {
  h.projetos = projetos;
  const html = renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter initialEntries={[rota]}>
          <BibliotecaPage />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
  return { html, sub: (h.chrome as Chrome).sub };
}

const limpa = { arquivos_limpos: true, total_cortes: 3, total_aprovados: 2 };
const noAr = { total_cortes: 2, total_aprovados: 2, total_publicados: 2 };

beforeEach(() => {
  h.projetos = [];
});

describe('a live limpa sem Fire pendente', () => {
  const casa = [
    projeto({ id: 'viva', titulo_live: 'Live viva', total_cortes: 3, total_aprovados: 1 }),
    projeto({ id: 'limpa', titulo_live: 'Live limpa', data_live: '20261125', ...limpa }),
    projeto({ id: 'limpaNoAr', titulo_live: 'Limpa no ar', ...noAr, arquivos_limpos: true }),
  ];

  it('sai da frase do estado da casa', () => {
    expect(estadoDaCasa([projeto({ total_cortes: 4, arquivos_limpos: true }), casa[0]])).toBe('1 live espera você.');
    expect(estadoDaCasa([projeto(limpa)])).toBe('Nenhuma live espera você.');
    expect(estadoDaCasa([casa[2]])).toBe('Tudo no ar.');
  });

  it('continua na grade, com o filtro "Todos"', () => {
    const { html } = abrir(casa, '/?filtro=todos');
    for (const titulo of ['Live viva', 'Live limpa', 'Limpa no ar']) expect(html).toContain(titulo);
  });
});

describe('com Fire pendente, a live fica (RN-15)', () => {
  const limpaComFire = projeto({ id: 'limpaFire', titulo_live: 'Limpa com Fire', ...limpa, fires_pendentes: 2 });
  const noArComFire = projeto({ id: 'noArFire', titulo_live: 'No ar com Fire', ...noAr, fires_pendentes: 1 });
  const comecada = projeto({ id: 'comecada', ...noAr, total_publicados: 1, fires_pendentes: 1 });

  it('na tela e na frase da casa', () => {
    const { html, sub } = abrir([limpaComFire, noArComFire], '/?filtro=todos');
    expect(html).toContain('Limpa com Fire');
    expect(html).toContain('No ar com Fire');
    expect(sub).toBe('2 lives têm Fire pendente.');
  });

  it('a limpa com o vídeo do Fire guardado ainda pede a publicação dele, e depois os shorts', () => {
    const guardado = projeto({
      ...limpa, fires_pendentes: 1, total_cortes: 5, total_aprovados: 5, total_video_pronto: 5, total_com_meta: 5, total_publicados: 4,
    });
    expect(proximoPasso(guardado)).toEqual({ texto: 'Publicar 1 corte', to: '/projetos/p1/final-review' });
    expect(proximoPasso({ ...guardado, total_publicados: 5 }).texto).toBe('Fazer os shorts de 1 Fire');
    expect(proximoPasso({ ...guardado, total_com_meta: 4 }).texto).toBe('Fazer os shorts de 1 Fire');
  });

  it('a ação do cartão é fazer os shorts, e não render de mídia que já saiu', () => {
    expect(proximoPasso(limpaComFire)).toEqual({ texto: 'Fazer os shorts de 2 Fires', to: '/shorts' });
    expect(proximoPasso(noArComFire)).toEqual({ texto: 'Fazer os shorts de 1 Fire', to: '/shorts' });
    expect(proximoPasso(comecada).texto).not.toContain('shorts');
  });
});

describe('a Biblioteca sem lives', () => {
  it('sem live nenhuma, é o canal novo', () => {
    expect(abrir([]).html).toContain('Cole o link de uma live');
  });
});
