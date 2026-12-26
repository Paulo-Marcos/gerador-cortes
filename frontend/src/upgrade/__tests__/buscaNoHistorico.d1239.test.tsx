import { createElement } from 'react';
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { telaDaRota } from '../upgradeRoutes';

// D-1239 (achado da auditoria da D-1202) · O histórico da casca guardava só o caminho:
// ⌘[ ⌘] e ⌘1…⌘4 voltavam para Shorts, Análises e Configurações no padrão. Cada lugar passa a
// guardar a ÚLTIMA busca daquela rota, e trocar de filtro não vira um lugar novo.

vi.mock('@/shared/atalhos/shortcuts', async (original) => ({
  ...(await original<typeof import('@/shared/atalhos/shortcuts')>()),
  overlayAberto: () => false,
}));

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

type Teclado = (e: unknown) => void;

/** A casca no que importa ao histórico: o hook de verdade, o roteador de verdade e o teclado. */
async function abrirCasca(entrada: string, guardado: Record<string, string> = {}) {
  // O histórico lê o `localStorage` ao carregar o módulo: cada caso tem uma cópia nova.
  vi.resetModules();
  const ouvintes = new Set<Teclado>();
  const global = globalThis as unknown as Record<string, unknown>;
  global.window = globalThis;
  // O Remotion ouve o `window` ao ser importado; o deste teste é o `globalThis`, sem eventos.
  global.addEventListener = () => undefined;
  global.localStorage = {
    getItem: (k: string) => guardado[k] ?? null,
    setItem: (k: string, v: string) => (guardado[k] = v),
  };
  const { useHistoricoDaTela } = await import('../UpgradeShell');
  function Sonda() {
    const { pathname, search } = useLocation();
    useHistoricoDaTela(telaDaRota(pathname), pathname, search, pathname, 'home');
    return null;
  }
  const roteador = createMemoryRouter([{ path: '*', element: createElement(Sonda) }], {
    initialEntries: [entrada],
  });
  ({ limpar } = montar(createElement(RouterProvider, { router: roteador }), guardado));
  // Os efeitos ainda não rodaram: o teclado deles cai aqui.
  global.addEventListener = (tipo: string, ouvinte: Teclado) => tipo === 'keydown' && ouvintes.add(ouvinte);
  global.removeEventListener = (_tipo: string, ouvinte: Teclado) => ouvintes.delete(ouvinte);
  await assentar();
  return {
    url: () => roteador.state.location.pathname + roteador.state.location.search,
    ir: async (destino: string, opcoes?: { replace: boolean }) => {
      await roteador.navigate(destino, opcoes);
      await assentar();
    },
    andar: async (passos: number) => {
      await roteador.navigate(passos);
      await assentar();
    },
    ctrl: async (key: string) => {
      ouvintes.forEach((o) => o({ key, ctrlKey: true, metaKey: false, altKey: false, shiftKey: false, preventDefault() {} }));
      await assentar();
    },
    gravado: () => JSON.parse(guardado['upgrade-historico']) as { atras: { to: string }[]; lugares: { to: string }[] },
  };
}

// Cada caso recarrega a casca inteira (o histórico lê o `localStorage` ao carregar), e a
// primeira carga passa dos 5 s de praxe numa máquina cheia.
describe('D-1239 · o histórico da casca guarda a busca da rota', { timeout: 30_000 }, () => {
  it('⌘[ volta com o filtro, e ⌘] avança com a busca do outro lado', async () => {
    const casca = await abrirCasca('/shorts');
    await casca.ir('/shorts?filtro=prontos');
    await casca.ir('/shorts?filtro=prontos&busca=pix', { replace: true });
    await casca.ir('/analises');
    await casca.ir('/analises?aba=llm-calls');

    await casca.ctrl('[');
    expect(casca.url()).toBe('/shorts?filtro=prontos&busca=pix');
    await casca.ctrl(']');
    expect(casca.url()).toBe('/analises?aba=llm-calls');
  });

  it('trocar de filtro não vira lugar novo: um ⌘[ já sai da tela', async () => {
    const casca = await abrirCasca('/canais');
    await casca.ir('/shorts');
    await casca.ir('/shorts?filtro=novos');
    await casca.ir('/shorts?filtro=prontos');
    expect(casca.gravado().atras.map((l) => l.to)).toEqual(['/canais', '/shorts?filtro=prontos']);

    await casca.ctrl('[');
    expect(casca.url()).toBe('/canais');
  });

  it('⌘1 leva ao outro lugar com a busca dele, e pula a rota em que se está, com qualquer filtro', async () => {
    const casca = await abrirCasca('/canais?aba=aplicacao');
    await casca.ir('/shorts?filtro=prontos');
    await casca.ir('/shorts?filtro=novos');
    expect(casca.gravado().lugares.map((l) => l.to)).toEqual(['/shorts?filtro=novos', '/canais?aba=aplicacao']);

    await casca.ctrl('1');
    expect(casca.url()).toBe('/canais?aba=aplicacao');
    await casca.ctrl('1');
    expect(casca.url()).toBe('/shorts?filtro=novos');
  });

  it('o voltar do navegador entre filtros e entre telas não desalinha o ⌘[', async () => {
    const casca = await abrirCasca('/canais');
    await casca.ir('/shorts');
    await casca.ir('/shorts?filtro=prontos');
    await casca.ir('/analises');

    await casca.andar(-1); // volta aos Shorts filtrados: é um "voltar" da casca
    expect(casca.gravado().atras.map((l) => l.to)).toEqual(['/canais', '/shorts?filtro=prontos']);
    await casca.andar(-1); // desfaz o filtro, na mesma tela
    expect(casca.gravado().atras.map((l) => l.to)).toEqual(['/canais', '/shorts']);

    await casca.ctrl(']');
    expect(casca.url()).toBe('/analises');
  });

  it('depois de recarregar, o histórico gravado ainda leva a busca', async () => {
    const guardado: Record<string, string> = {};
    const antes = await abrirCasca('/shorts?filtro=prontos', guardado);
    await antes.ir('/analises');
    await limpar();

    const depois = await abrirCasca('/analises', guardado);
    await depois.ctrl('[');
    expect(depois.url()).toBe('/shorts?filtro=prontos');
  });
});
