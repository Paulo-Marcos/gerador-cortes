import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { esperarPrimarios } from '@/shared/qualidade/__tests__/primariosDaTela';
import type { Projeto } from '@/types/models';
import type { Chrome } from '@/upgrade/UpgradeChrome';
import BibliotecaPage from '../BibliotecaPage';
import { liveDoDestaque, proximoPasso } from '../proximoPasso';
import { comFirePendente, diasDaRegua, esperandoVoce, estadoDaCasa, prontasParaLimpar } from '../regrasDaBiblioteca';
import { projeto } from './fixtures/projetoDaSala';

// D-1271: na sala, só as lives em que o operador vai mexer. A limpa sem Fire pendente
// fica na lista completa.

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

/** O HTML de UMA seção: o título da live aparece também na régua e no "Continue". */
const secao = (html: string, titulo: string) =>
  html.match(new RegExp(`<section aria-label="${titulo}".*?</section>`, 's'))?.[0] ?? '';
const cartoes = (html: string) => [...html.matchAll(/role="article" aria-label="([^"]*)"/g)].map((m) => m[1]);

const ids = (lives: Projeto[]) => lives.map((p) => p.id);
const limpa = { arquivos_limpos: true, total_cortes: 3, total_aprovados: 2 };
const noAr = { total_cortes: 2, total_aprovados: 2, total_publicados: 2 };

beforeEach(() => {
  h.projetos = [];
});

describe('a live limpa sem Fire pendente sai da sala', () => {
  const casa = [
    projeto({ id: 'viva', titulo_live: 'Live viva', total_cortes: 3, total_aprovados: 1 }),
    projeto({ id: 'limpa', titulo_live: 'Live limpa', data_live: '20261125', ...limpa }),
    projeto({ id: 'limpaNoAr', titulo_live: 'Limpa no ar', ...noAr, arquivos_limpos: true }),
  ];

  it('de todas as seções: "Continue", régua, colunas; e segue contada em "Ver as N lives"', () => {
    const { html } = abrir(casa);
    expect(html).toContain('Live viva');
    expect(html).not.toContain('Live limpa');
    expect(html).not.toContain('Limpa no ar');
    expect(html).toContain('Ver as 3 lives');
  });

  it('da frase do estado da casa', () => {
    expect(estadoDaCasa([projeto({ total_cortes: 4, arquivos_limpos: true }), casa[0]])).toBe('1 live espera você.');
    expect(estadoDaCasa([projeto(limpa)])).toBe('Nenhuma live espera você.');
    expect(estadoDaCasa([casa[2]])).toBe('Tudo no ar.');
  });

  it('continua na lista completa', () => {
    const { html } = abrir(casa, '/?ver=todas');
    for (const titulo of ['Live viva', 'Live limpa', 'Limpa no ar']) expect(html).toContain(titulo);
  });
});

describe('com Fire pendente, a live fica (RN-15)', () => {
  const limpaComFire = projeto({ id: 'limpaFire', titulo_live: 'Limpa com Fire', ...limpa, fires_pendentes: 2 });
  const noArComFire = projeto({ id: 'noArFire', titulo_live: 'No ar com Fire', ...noAr, fires_pendentes: 1 });
  const comecada = projeto({ id: 'comecada', ...noAr, total_publicados: 1, fires_pendentes: 1 });

  it('em "Com Fire pendente", todas, menos a do destaque e as que já estão em "Esperando você"', () => {
    expect(ids(comFirePendente([limpaComFire, noArComFire, comecada], undefined)).sort()).toEqual(['limpaFire', 'noArFire']);
    expect(ids(esperandoVoce([limpaComFire, noArComFire, comecada], undefined))).toEqual(['comecada']);
    expect(ids(comFirePendente([limpaComFire, noArComFire], 'limpaFire'))).toEqual(['noArFire']);
    const muitas = Array.from({ length: 9 }, (_, i) => projeto({ id: `f${i}`, ...noAr, fires_pendentes: 1 }));
    expect(comFirePendente(muitas, undefined)).toHaveLength(9);
  });

  it('na tela, na frase da casa e no "Continue"', () => {
    const { html, sub } = abrir([limpaComFire, noArComFire]);
    expect(html).toContain('Limpa com Fire');
    expect(html).toContain('No ar com Fire');
    expect(sub).toBe('2 lives têm Fire pendente.');
    const semTrabalho = projeto({ id: 'noAr', ...noAr, data_live: '20261201' });
    const outra = projeto({ id: 'outra', ...noAr, data_live: '20261130', fires_pendentes: 1 });
    expect(liveDoDestaque([outra, noArComFire], [{ to: '/projetos/noArFire' }])?.id).toBe('noArFire');
    expect(liveDoDestaque([semTrabalho, noArComFire], [])?.id).toBe('noArFire');
    expect(liveDoDestaque([semTrabalho, noArComFire], [{ to: '/projetos/noArFire' }])?.id).toBe('noArFire');
  });

  it('cada coluna da tela traz os cartões das suas lives', () => {
    const { html } = abrir([
      projeto({ id: 'destaque', titulo_live: 'A do destaque', data_live: '20261130', total_cortes: 3, total_aprovados: 1 }),
      projeto({ id: 'parada', titulo_live: 'Comecei e parei', data_live: '20261101', total_cortes: 3, total_aprovados: 1 }),
      limpaComFire,
      noArComFire,
      projeto({ id: 'pronta', titulo_live: 'Pronta', ...noAr }),
    ]);
    expect(cartoes(secao(html, 'Esperando você'))).toEqual(['Comecei e parei']);
    expect(cartoes(secao(html, 'Com Fire pendente')).sort()).toEqual(['Limpa com Fire', 'No ar com Fire']);
    expect(cartoes(secao(html, 'Prontas para limpar'))).toEqual(['Pronta']);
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

describe('o que a sala mostra', () => {
  it('a régua traz as 8 baixadas por último, pelo download e não pela data da live', () => {
    const lives = Array.from({ length: 9 }, (_, i) =>
      projeto({ id: `l${i}`, criado_em: `2026-11-${10 + i}T10:00:00`, data_live: `202610${28 - i}` }),
    );
    const naRegua = diasDaRegua(lives, new Date(2026, 10, 28)).flatMap((d) => d.lives.map((l) => l.id));
    expect(naRegua).toEqual(['l1', 'l2', 'l3', 'l4', 'l5', 'l6', 'l7', 'l8']);
  });

  it('a live que acabou de chegar, ainda sem data, entra na régua pelo dia em que foi baixada', () => {
    const [casa] = diasDaRegua([projeto({ id: 'nova', data_live: '', status: 'baixando' })], new Date(2026, 10, 20));
    expect(casa).toMatchObject({ data: '2026-11-20', lives: [{ id: 'nova' }] });
    // `criado_em` vem em UTC: o dia é o do relógio do operador, qualquer que seja o fuso.
    const tarde = new Date(2026, 11, 2, 22, 30);
    const [deNoite] = diasDaRegua([projeto({ data_live: '', criado_em: tarde.toISOString().slice(0, 19) })], tarde);
    expect(deNoite).toMatchObject({ data: '2026-12-02', hoje: true });
  });

  it('"Esperando você" é a começada que falta publicar: aprovada ou com corte no ar', () => {
    const casa = [
      projeto({ id: 'nuncaTocada', total_cortes: 4 }),
      projeto({ id: 'aprovou', total_cortes: 4, total_aprovados: 1 }),
      projeto({ id: 'publicouUm', total_cortes: 4, total_publicados: 1 }),
      projeto({ id: 'todaNoAr', ...noAr }),
    ];
    expect(ids(esperandoVoce(casa, undefined)).sort()).toEqual(['aprovou', 'publicouUm']);
    expect(ids(esperandoVoce(casa, 'aprovou'))).toEqual(['publicouUm']);
  });

  it('a publicada inteira, sem Fire e não limpa, entra em "Prontas para limpar"', () => {
    const pronta = projeto({ id: 'pronta', titulo_live: 'Pronta', ...noAr });
    expect(ids(prontasParaLimpar([pronta, projeto({ id: 'fire', ...noAr, fires_pendentes: 1 })]))).toEqual(['pronta']);
    const cinco = Array.from({ length: 5 }, (_, i) => projeto({ id: `p${i}`, ...noAr }));
    expect(prontasParaLimpar(cinco)).toHaveLength(4);
    const { html } = abrir([projeto({ id: 'x', total_cortes: 2, total_aprovados: 1 }), pronta]);
    expect(cartoes(secao(html, 'Prontas para limpar'))).toEqual(['Pronta']);
    // Sozinha na sala ela é o "Continue", que não tem o Limpar: o cartão da seção fica.
    expect(cartoes(secao(abrir([pronta]).html, 'Prontas para limpar'))).toEqual(['Pronta']);
    expect(abrir([projeto({ id: 'x', total_cortes: 2, total_aprovados: 1 })]).html).not.toContain('Prontas para limpar');
  });
});

describe('a sala sem lives', () => {
  it('com lives só na lista completa, diz o que falta e não se passa por canal novo', () => {
    const { html } = abrir([projeto({ id: 'a', ...limpa }), projeto({ id: 'b', ...limpa })]);
    expect(html).toContain('Nenhuma live para mexer agora');
    expect(html).toContain('lista completa');
    expect(html).toContain('Ver as 2 lives');
    expect(html).not.toContain('Cole o link de uma live');
    esperarPrimarios(html, 'Biblioteca');
  });

  it('sem live nenhuma, é o canal novo', () => {
    expect(abrir([]).html).toContain('Cole o link de uma live');
  });
});
