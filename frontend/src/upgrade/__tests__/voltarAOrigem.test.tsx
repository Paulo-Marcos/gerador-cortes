import { createElement, type MouseEvent, type ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createMemoryRouter, MemoryRouter, RouterProvider, useBlocker, type Blocker } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import Erro404Page from '../Erro404Page';
import { LinhaDoTopo } from '../LinhaDoTopo';
import { telaDaRota, trilhaDaTela } from '../upgradeRoutes';
import { SetaParaAOrigem, useVoltarAOrigem } from '../voltarDaTela';

// No Editor, na Pós e em Metadados a seta do topo apontava para a própria tela ("Voltar para
// Cortes" → `/cortes`, que reabre num corte): não se saía dela. Na Revisão ela ia sempre à
// live. Quem veio da live com filtro, da Biblioteca ou de outra etapa volta para lá. O 404
// aberto pelo endereço saía do app.

/** O que o navegador guarda desta aba: as entradas do app e em qual delas se está. */
const aba = { urls: [] as string[], indice: 0 };
const navigation = {
  get currentEntry() {
    return { index: aba.indice, url: `http://localhost${aba.urls[aba.indice]}` };
  },
  entries: () => aba.urls.map((u, index) => ({ index, url: `http://localhost${u}` })),
};

function abrir(...urls: string[]) {
  aba.urls = urls;
  aba.indice = urls.length - 1;
}

beforeEach(() => {
  vi.stubGlobal('window', globalThis);
  vi.stubGlobal('navigation', navigation);
});
afterEach(() => vi.unstubAllGlobals());

const EDITOR = '/projetos/p1/cortes/c9';
const POS = '/projetos/p1/post-production?corte=c9';
const METADADOS = '/projetos/p1/metadados?corte=c9';
const REVISAO = '/projetos/p1/final-review?corte=c9';
const TELAS_DO_CORTE = [
  ['Editor', EDITOR, '/projetos/p1/cortes/c10?fase=1'],
  ['Pós', POS, '/projetos/p1/post-production?corte=c10'],
  ['Metadados', METADADOS, '/projetos/p1/metadados?corte=c10'],
  ['Revisão', REVISAO, '/projetos/p1/final-review?corte=c10'],
] as const;
const ORIGENS = [
  ['a live filtrada', '/projetos/p1?filtro=no-ar&busca=renda', 'LIVE 267'],
  ['a Biblioteca filtrada', '/projetos?filtro=andamento', 'Biblioteca'],
  ['Shorts', '/shorts?filtro=prontos', 'Shorts'],
  ['a Fila', '/fila', 'Fila'],
  ['a mesma etapa de outra live', '', ''],
] as const;

/** A seta que a linha do topo desenha na tela aberta, com a trilha que a casca monta. */
function setaDaTela() {
  const url = aba.urls[aba.indice];
  const html = renderToStaticMarkup(
    <MemoryRouter initialEntries={[url]}>
      <LinhaDoTopo trilha={trilhaDaTela(telaDaRota(url.split('?')[0]), ['LIVE 267', '#9'], 'p1')} />
    </MemoryRouter>,
  );
  const seta = /<a [^>]*aria-label="Voltar para [^>]*>/.exec(html)?.[0] ?? '';
  const ler = (atributo: string) => new RegExp(`${atributo}="([^"]*)"`).exec(seta)?.[1].replaceAll('&amp;', '&');
  return { rotulo: ler('aria-label'), href: ler('href') };
}

describe.each(TELAS_DO_CORTE)('%s: para onde a seta aponta', (_nome, tela, outroCorte) => {
  it.each(ORIGENS)('veio de %s', (_origem, url, texto) => {
    const origem = url || tela.replace('p1', 'p2');
    abrir('/atalhos', origem, tela);
    const { rotulo, href } = setaDaTela();
    expect(href).toBe(origem);
    if (texto) expect(rotulo).toBe(`Voltar para ${texto}`);
  });

  it('trocar de corte não muda a origem', () => {
    abrir('/projetos/p1?filtro=no-ar', tela, outroCorte, tela);
    expect(setaDaTela().href).toBe('/projetos/p1?filtro=no-ar');
  });

  it('aberta pelo endereço, ou num navegador sem a lista de entradas, é a live do corte', () => {
    const daLive = { rotulo: 'Voltar para LIVE 267', href: '/projetos/p1' };
    abrir(tela);
    expect(setaDaTela()).toEqual(daLive);
    abrir('/projetos', tela);
    vi.stubGlobal('navigation', undefined);
    expect(setaDaTela()).toEqual(daLive);
  });
});

describe('de uma etapa para outra', () => {
  it.each([
    [EDITOR, POS, 'Cortes'],
    [POS, METADADOS, 'Pós'],
    [METADADOS, EDITOR, 'Metadados'],
    [POS, REVISAO, 'Pós'],
    [REVISAO, POS, 'Revisão'],
  ])('%s → %s volta à etapa anterior', (origem, tela, texto) => {
    abrir('/projetos/p1', origem, tela);
    expect(setaDaTela()).toEqual({ rotulo: `Voltar para ${texto}`, href: origem });
  });
});

describe('o clique', () => {
  let limpar: () => Promise<void> = async () => undefined;
  afterEach(async () => {
    await limpar();
    limpar = async () => undefined;
  });

  /** Anda por `urls` num roteador de verdade; o histórico da aba acompanha cada passo. */
  async function andarPor(urls: string[], sonda: () => void) {
    function Sonda() {
      sonda();
      return null;
    }
    const roteador = createMemoryRouter([{ path: '*', element: createElement(Sonda) }], { initialEntries: [urls[0]] });
    abrir(urls[0]);
    let chave = roteador.state.location.key;
    const chaves = [chave];
    roteador.subscribe(({ location, historyAction }) => {
      if (location.key === chave) return;
      chave = location.key;
      if (historyAction === 'POP') {
        aba.indice = chaves.indexOf(chave);
        return;
      }
      if (historyAction === 'PUSH') aba.indice += 1;
      chaves.splice(aba.indice, chaves.length, chave);
      aba.urls.splice(aba.indice, aba.urls.length, location.pathname + location.search);
    });
    ({ limpar } = montar(createElement(RouterProvider, { router: roteador })));
    vi.stubGlobal('navigation', navigation);
    await assentar();
    for (const url of urls.slice(1)) {
      await roteador.navigate(url);
      await assentar();
    }
    return {
      irPara: async (url: string) => {
        await roteador.navigate(url);
        await assentar();
      },
      url: () => roteador.state.location.pathname + roteador.state.location.search,
      voltarDoNavegador: async () => {
        await roteador.navigate(-1);
        await assentar();
      },
    };
  }

  async function naTela(urls: string[]) {
    let seta!: ReactElement<{ onClick: (e: MouseEvent) => void }>;
    const app = await andarPor(urls, () => {
      seta = SetaParaAOrigem({ padrao: { para: '/projetos/p1', texto: 'LIVE 267' } }) as typeof seta;
    });
    const clicar = async (teclas: Partial<MouseEvent> = {}) => {
      const preventDefault = vi.fn();
      seta.props.onClick({ preventDefault, ...teclas } as unknown as MouseEvent);
      await assentar();
      return preventDefault;
    };
    return { ...app, clicar };
  }

  it.each(TELAS_DO_CORTE)('%s: volta à origem com o filtro, e o navegador não devolve à tela', async (_nome, tela, outroCorte) => {
    const app = await naTela(['/atalhos', '/projetos/p1?filtro=no-ar', tela, outroCorte]);
    await app.clicar();
    expect(app.url()).toBe('/projetos/p1?filtro=no-ar');
    await app.voltarDoNavegador();
    expect(app.url()).toBe('/atalhos');
  });

  it.each(TELAS_DO_CORTE)('%s: aberta pelo endereço, a live toma o lugar da tela no histórico', async (_nome, tela, outroCorte) => {
    const direto = await naTela([tela]);
    await direto.clicar();
    expect(aba.urls).toEqual(['/projetos/p1']);
    await limpar();
    const depoisDeTrocarDeCorte = await naTela([tela, outroCorte, tela]);
    await depoisDeTrocarDeCorte.clicar();
    expect(depoisDeTrocarDeCorte.url()).toBe('/projetos/p1');
    expect(aba.indice).toBe(0);
  });

  // O Editor e a Pós seguram a saída com ajuste por gravar; se a gravação falha, a tela fica.
  it('saída barrada e desistida não desvia a navegação seguinte', async () => {
    let barrar = false;
    let bloqueio!: Blocker;
    let voltar!: () => void;
    const app = await andarPor([EDITOR, '/projetos/p1/cortes/c10'], () => {
      bloqueio = useBlocker(() => barrar);
      ({ voltar } = useVoltarAOrigem({ para: '/projetos/p1', texto: 'LIVE 267' }));
    });
    barrar = true;
    voltar();
    await assentar();
    expect(bloqueio.state).toBe('blocked');
    bloqueio.reset?.();
    barrar = false;
    await assentar();
    await app.irPara('/projetos/p1/cortes/c11');
    expect(app.url()).toBe('/projetos/p1/cortes/c11');
  });

  it('abrir em outra aba é do navegador', async () => {
    const app = await naTela(['/projetos', EDITOR]);
    expect(await app.clicar({ ctrlKey: true })).not.toHaveBeenCalled();
    expect(app.url()).toBe(EDITOR);
  });

  it('404: volta à origem; aberta pelo endereço, vai à Biblioteca e não sai do app', async () => {
    const na404 = async (urls: string[]) => {
      let voltar!: () => void;
      const app = await andarPor(urls, () => {
        ({ voltar } = useVoltarAOrigem({ para: '/projetos', texto: 'Biblioteca' }));
      });
      voltar();
      await assentar();
      return app.url();
    };
    expect(await na404(['/shorts?filtro=prontos', '/nao-existe'])).toBe('/shorts?filtro=prontos');
    await limpar();
    expect(await na404(['/nao-existe'])).toBe('/projetos');
  });
});

describe('a página 404 diz para onde o Voltar leva', () => {
  it.each([
    [['/shorts?filtro=prontos', '/nao-existe'], 'Shorts'],
    [['/nao-existe'], 'Biblioteca'],
  ])('%j', (urls, texto) => {
    abrir(...urls);
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/nao-existe']}>
        <Erro404Page />
      </MemoryRouter>,
    );
    expect(html).toContain(`title="Voltar para ${texto}"`);
  });
});
