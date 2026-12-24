import { createElement, type MouseEvent, type ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createMemoryRouter, MemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { LinhaDoTopo } from '../LinhaDoTopo';
import { trilhaDaTela } from '../upgradeRoutes';
import { SetaDeVoltar, VINDO_DA_LISTA, voltarDaTela } from '../voltarDaTela';

// Na curadoria e no workspace de um Fire, a seta do topo levava à linha do corte na live
// (`/projetos/p1?corte=c9`), que é a migalha de cima. Quem veio da lista de Shorts volta a ela.

const ROTULOS = [
  { texto: 'Live', to: '/projetos/p1' },
  { texto: 'Corte #9', to: '/projetos/p1?corte=c9' },
];

describe('para onde a seta leva', () => {
  it.each([
    ['fire', '/shorts/c9'],
    ['prateleira', '/shorts/c9/workspace'],
  ] as const)('%s: a seta desenhada aponta para Shorts, não para o corte', (tela, rota) => {
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={[rota]}>
        <LinhaDoTopo trilha={trilhaDaTela(tela, ROTULOS)} />
      </MemoryRouter>,
    );
    const seta = /<a [^>]*aria-label="Voltar para [^>]*>/.exec(html)?.[0] ?? '';
    expect(seta).toContain('aria-label="Voltar para Shorts"');
    expect(seta).toContain('href="/shorts"');
  });

  it('tela sem regra própria segue a migalha de cima', () => {
    expect(voltarDaTela('projeto')).toBeUndefined();
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/projetos/p1']}>
        <LinhaDoTopo trilha={trilhaDaTela('projeto', ['Live'], 'p1')} />
      </MemoryRouter>,
    );
    expect(html).toMatch(/<a [^>]*aria-label="Voltar para Biblioteca"[^>]*>/);
  });
});

describe('o clique na seta', () => {
  let limpar: () => Promise<void> = async () => undefined;
  afterEach(async () => {
    await limpar();
    limpar = async () => undefined;
  });

  async function noCorte(estado?: object) {
    let seta!: ReactElement<{ onClick: (e: MouseEvent) => void }>;
    function Sonda() {
      seta = SetaDeVoltar({ para: '/shorts', texto: 'Shorts' }) as typeof seta;
      return null;
    }
    const roteador = createMemoryRouter([{ path: '*', element: createElement(Sonda) }], { initialEntries: ['/projetos', '/shorts?filtro=prontos'] });
    ({ limpar } = montar(createElement(RouterProvider, { router: roteador })));
    await assentar();
    await roteador.navigate('/shorts/c9', { state: estado });
    await assentar();
    const clicar = async (teclas: Partial<MouseEvent> = {}) => {
      const preventDefault = vi.fn();
      seta.props.onClick({ preventDefault, ...teclas } as unknown as MouseEvent);
      await assentar();
      return preventDefault;
    };
    const url = () => roteador.state.location.pathname + roteador.state.location.search;
    return { clicar, url, voltarDoNavegador: async () => { await roteador.navigate(-1); await assentar(); } };
  }

  it('vindo da lista, volta a ela com o filtro, e o voltar do navegador não devolve ao corte', async () => {
    const tela = await noCorte(VINDO_DA_LISTA);
    expect(await tela.clicar()).toHaveBeenCalledOnce();
    expect(tela.url()).toBe('/shorts?filtro=prontos');
    await tela.voltarDoNavegador();
    expect(tela.url()).toBe('/projetos');
  });

  it('por outro caminho, ou abrindo em outra aba, o clique é o do link', async () => {
    const semMarca = await noCorte();
    expect(await semMarca.clicar()).not.toHaveBeenCalled();
    await limpar();
    const outraAba = await noCorte(VINDO_DA_LISTA);
    expect(await outraAba.clicar({ ctrlKey: true })).not.toHaveBeenCalled();
    expect(outraAba.url()).toBe('/shorts/c9');
  });
});
