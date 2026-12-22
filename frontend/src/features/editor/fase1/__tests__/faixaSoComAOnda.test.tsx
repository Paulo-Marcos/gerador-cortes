import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '../../__tests__/domMinimo';
import { montarComFoco, type No } from '../../__tests__/domComFoco';

// #567: a faixa da linha do tempo mostra só a onda de áudio. As miniaturas do vídeo saíram
// (ocupavam 40 px acima dela e não ajudavam na edição), e a onda ficou com o espaço. O
// painel de verdade monta com um corte aberto e um wavesurfer falso, e a onda tem de seguir
// respondendo a clique, zoom e agulha sem a tira.

type Roda = { ctrlKey: boolean; metaKey: boolean; deltaY: number; preventDefault: () => void; stopPropagation: () => void };
type OndaFalsa = { emitir: (evento: string, valor?: number) => void; zooms: number[]; cursor: { style: { left: string } } };

const h = vi.hoisted(() => ({ ondas: [] as OndaFalsa[], pedidos: [] as string[] }));

vi.mock('wavesurfer.js/dist/plugins/regions.esm.js', () => ({
  default: { create: () => ({ on: () => undefined, clearRegions: () => undefined, addRegion: () => ({}), getRegions: () => [] }) },
}));

vi.mock('wavesurfer.js', () => ({
  default: {
    create: ({ container }: { container: object }) => {
      const cursor = { isConnected: true, style: { left: '' }, querySelector: () => ({ textContent: '' }), appendChild: () => undefined };
      Object.defineProperty(container, 'firstElementChild', {
        configurable: true,
        value: { shadowRoot: { querySelector: (seletor: string) => (seletor === '.cursor' ? cursor : null) } },
      });
      const ouvintes = new Map<string, (valor?: number) => void>();
      const zooms: number[] = [];
      h.ondas.push({ emitir: (evento, valor) => ouvintes.get(evento)?.(valor), zooms, cursor });
      return {
        on: (evento: string, ouvinte: () => void) => {
          ouvintes.set(evento, ouvinte);
          return () => ouvintes.delete(evento);
        },
        registerPlugin: () => undefined,
        setVolume: () => undefined,
        load: async () => undefined,
        zoom: (pxPorSegundo: number) => zooms.push(pxPorSegundo),
        getDuration: () => 120,
        getScroll: () => 0,
        getWidth: () => 800,
        getWrapper: () => ({ scrollWidth: 2400 }),
        destroy: () => undefined,
      };
    },
  },
}));

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  fetchWaveformPeaks: async () => ({ peaks: [0], duration_sec: 120 }),
}));
vi.mock('@/components/ui/tooltip', () => ({ Tooltip: ({ children }: { children: ReactNode }) => children }));

const OFFSET = 90;
const classe = (no: No) => no.getAttribute('class') ?? '';

let quadros: (() => void)[] = [];
let limpar: (() => Promise<void>) | null = null;
const aoNavegar = vi.fn();

function rodarUmQuadro() {
  const daVez = quadros;
  quadros = [];
  daVez.forEach((quadro) => quadro());
}

/** Abre o painel com um corte e a onda pronta; devolve a moldura da faixa e a roda do mouse. */
async function abrirAFaixa() {
  const { TimelinePanel } = await import('../TimelinePanel');
  const cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const tela = montarComFoco(
    <QueryClientProvider client={cliente}>
      <TimelinePanel
        corteId="c1"
        audioSrc="a.mp3"
        waveformPeaksSrc="picos"
        audioOffsetSec={OFFSET}
        inicioSeg={100}
        fimSeg={200}
        desvios={[]}
        currentTime={120}
        playbackRate={1}
        onSeek={aoNavegar}
        onChangeSpeed={() => undefined}
      />
    </QueryClientProvider>,
  );
  limpar = tela.limpar;
  const rodas = new Map<No, (e: Roda) => void>();
  const criar = tela.documento.createElement.bind(tela.documento);
  // O DOM mínimo não guarda ouvintes nativos, e o zoom pela roda é um deles.
  tela.documento.createElement = (tag: string) => {
    const no = criar(tag);
    const ouvir = (evento: string, ouvinte: (e: Roda) => void) => {
      if (evento === 'wheel') rodas.set(no, ouvinte);
    };
    return Object.assign(no, { addEventListener: ouvir });
  };
  await assentar();
  h.ondas.at(-1)!.emitir('ready');
  rodarUmQuadro();
  await assentar();

  const onda = tela.documento.body.achar((no) => classe(no).includes('onda-com-foco'))!;
  const moldura = onda.parentNode!.parentNode!;
  const girar = (deltaY: number, ctrlKey: boolean) =>
    rodas.get(moldura)!({ ctrlKey, metaKey: false, deltaY, preventDefault() {}, stopPropagation() {} });
  return { onda, moldura, girar };
}

beforeEach(() => {
  quadros = [];
  h.ondas.length = 0;
  h.pedidos.length = 0;
  aoNavegar.mockClear();
  vi.resetModules();
  // Sem origem absoluta o pedido morre antes do `fetch`, e a lista ficaria vazia à toa.
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  vi.stubGlobal('requestAnimationFrame', (quadro: () => void) => quadros.push(quadro));
  vi.stubGlobal('cancelAnimationFrame', () => undefined);
  vi.stubGlobal('getComputedStyle', () => ({ getPropertyValue: () => '' }));
  vi.stubGlobal('fetch', async (pedido: Request | string) => {
    h.pedidos.push(typeof pedido === 'string' ? pedido : pedido.url);
    return new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } });
  });
});

afterEach(async () => {
  await limpar?.();
  limpar = null;
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe('a faixa da linha do tempo só com a onda (#567)', () => {
  it('com um corte aberto, há só a onda e a régua: a onda começa no topo e ocupa a sobra', async () => {
    const { onda, moldura } = await abrirAFaixa();

    expect(moldura.childNodes).toHaveLength(2);
    const [areaDaOnda, regua] = moldura.childNodes;
    expect(areaDaOnda).toBe(onda.parentNode);
    expect(classe(areaDaOnda).split(' ')).toContain('flex-1');
    expect(regua.textContent).toContain('00:01:40');
  });

  it('abrir o corte não pede quadros do vídeo ao backend', async () => {
    await abrirAFaixa();

    expect(h.pedidos.filter((url) => url.includes('quadros'))).toEqual([]);
  });

  it('clicar na onda leva o player ao instante da live', async () => {
    await abrirAFaixa();

    h.ondas.at(-1)!.emitir('interaction', 30);

    expect(aoNavegar).toHaveBeenCalledExactlyOnceWith(OFFSET + 30);
  });

  it('Ctrl + roda aproxima e afasta a onda; a roda sozinha não', async () => {
    const { girar } = await abrirAFaixa();
    const { zooms } = h.ondas.at(-1)!;
    zooms.length = 0;

    girar(-1, false);
    await assentar();
    expect(zooms).toEqual([]);

    girar(-1, true);
    await assentar();
    girar(1, true);
    await assentar();
    expect(zooms.map((zoom) => Math.round(zoom))).toEqual([55, 50]);
  });

  it('a agulha fica no instante do player, no eixo da onda', async () => {
    await abrirAFaixa();

    // 120 s da live = 30 s do áudio, num total de 120 s.
    expect(h.ondas.at(-1)!.cursor.style.left).toBe('25%');
  });
});
