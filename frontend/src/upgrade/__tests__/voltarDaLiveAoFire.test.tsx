import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { LinhaDoTopo } from '../LinhaDoTopo';
import { telaDaRota, trilhaDaTela } from '../upgradeRoutes';

// "Ver o corte na live" (#651) leva do Fire à live, e dali a seta ia à Biblioteca: quem só foi
// conferir o corte perdia o short em que estava. Vindo de um Fire, a seta devolve a ele; por
// qualquer outro caminho, a live segue voltando à Biblioteca.

const aba = { urls: [] as string[], indice: 0 };
const entrada = (index: number) => ({ index, url: `http://localhost${aba.urls[index]}` });
const navigation = {
  get currentEntry() {
    return entrada(aba.indice);
  },
  entries: () => aba.urls.map((_, index) => entrada(index)),
};

beforeEach(() => {
  vi.stubGlobal('window', globalThis);
  vi.stubGlobal('navigation', navigation);
});
afterEach(() => vi.unstubAllGlobals());

const LIVE = '/projetos/p1?corte=c9';
const BIBLIOTECA = { rotulo: 'Voltar para Biblioteca', href: '/projetos' };

/** A seta da última tela de `urls`, a que está aberta. */
function setaDepoisDe(...urls: string[]) {
  aba.urls = urls;
  aba.indice = urls.length - 1;
  const url = urls[aba.indice];
  const html = renderToStaticMarkup(
    <MemoryRouter initialEntries={[url]}>
      <LinhaDoTopo trilha={trilhaDaTela(telaDaRota(url.split('?')[0]), ['LIVE 267'], 'p1')} />
    </MemoryRouter>,
  );
  const seta = /<a [^>]*aria-label="Voltar para [^>]*>/.exec(html)?.[0] ?? '';
  const ler = (atributo: string) => new RegExp(`${atributo}="([^"]*)"`).exec(seta)?.[1].replaceAll('&amp;', '&');
  return { rotulo: ler('aria-label'), href: ler('href') };
}

describe('a seta da live, vindo de um Fire', () => {
  it.each([
    ['curadoria', '/shorts/c9', 'Curadoria do Fire'],
    ['prateleira', '/shorts/c9/workspace', 'Prateleira do Fire'],
  ])('%s: devolve ao short', (_nome, fire, nome) => {
    expect(setaDepoisDe('/shorts?filtro=prontos', fire, LIVE)).toEqual({ rotulo: `Voltar para ${nome}`, href: fire });
  });

  it('mexer no filtro da live não perde a origem', () => {
    expect(setaDepoisDe('/shorts/c9', LIVE, '/projetos/p1?riscados=visiveis').href).toBe('/shorts/c9');
  });
});

describe('a seta da live, por outro caminho, segue à Biblioteca', () => {
  it.each([
    ['da Biblioteca', ['/projetos?filtro=andamento', LIVE]],
    ['da lista de Shorts', ['/shorts', LIVE]],
    ['do Editor', ['/projetos/p1/cortes/c9', LIVE]],
    ['pelo endereço', [LIVE]],
    ['com o Fire mais atrás', ['/shorts/c9', '/projetos', LIVE]],
  ])('%s', (_nome, urls) => {
    expect(setaDepoisDe(...urls)).toEqual(BIBLIOTECA);
  });

  it('num navegador sem a lista de entradas', () => {
    vi.stubGlobal('navigation', undefined);
    expect(setaDepoisDe('/shorts/c9', LIVE)).toEqual(BIBLIOTECA);
  });
});
