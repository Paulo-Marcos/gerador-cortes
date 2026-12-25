import type { ReactNode } from 'react';
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Desvio } from '@/types/models';
import { assentar } from '../../__tests__/domMinimo';
import { clicar, montarComFoco, type No } from '../../__tests__/domComFoco';

// O que o editor combina com a onda: o clique que busca, o trecho mexido que vira edição e a
// onda antiga que sai de cena ao trocar de corte. Nada disso tinha teste, e trocar a versão do
// wavesurfer podia desfazer qualquer um em silêncio.

type Onda = ReturnType<typeof criarOnda>;
type Picos = { peaks: number[]; duration_sec: number };

function criarOnda() {
  const ouvintes: Record<string, (...args: never[]) => void> = {};
  const onda = {
    cargas: [] as unknown[][],
    zooms: [] as number[],
    destruida: 0,
    on: (evento: string, ouvinte: (...args: never[]) => void) => {
      ouvintes[evento] = ouvinte;
      return () => undefined;
    },
    emitir: (evento: string, ...args: unknown[]) => ouvintes[evento]?.(...(args as never[])),
    registerPlugin: () => undefined,
    setVolume: () => undefined,
    getDuration: () => 120,
    getWidth: () => 800,
    zoom: (px: number) => void onda.zooms.push(px),
    load: async (...args: unknown[]) => void onda.cargas.push(args),
    destroy: () => void (onda.destruida += 1),
  };
  return onda;
}

const h = vi.hoisted(() => ({
  ondas: [] as unknown[],
  regioes: [] as { emitir: (evento: string, regiao: object) => void }[],
  picos: {} as Record<string, { entregar: (picos: unknown) => void; falhar: () => void }>,
}));
const ondas = h.ondas as Onda[];

vi.mock('wavesurfer.js', () => ({
  default: {
    create: () => {
      const onda = criarOnda();
      h.ondas.push(onda);
      return onda;
    },
  },
}));
vi.mock('wavesurfer.js/dist/plugins/regions.esm.js', () => ({
  default: {
    create: () => {
      const ouvintes: Record<string, (regiao: object) => void> = {};
      const plugin = {
        on: (evento: string, ouvinte: (regiao: object) => void) => {
          ouvintes[evento] = ouvinte;
          return () => undefined;
        },
        emitir: (evento: string, regiao: object) => ouvintes[evento]?.(regiao),
        getRegions: () => [],
        clearRegions: () => undefined,
        addRegion: () => ({}),
      };
      h.regioes.push(plugin);
      return plugin;
    },
  },
}));
vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  fetchWaveformPeaks: (de: string) =>
    new Promise((entregar, recusar) => {
      h.picos[de] = { entregar, falhar: () => recusar(new Error('sem picos')) };
    }),
}));
vi.mock('@/components/ui/tooltip', () => ({ Tooltip: ({ children }: { children: ReactNode }) => children }));

const { TimelinePanel } = await import('../TimelinePanel');

const PICOS: Picos = { peaks: [0, 1], duration_sec: 120 };
const buscas: number[] = [];
const edicoes: unknown[][] = [];
let abrirCorte: (nome: string) => void;

function Tela() {
  const [corte, setCorte] = useState('c1');
  abrirCorte = setCorte;
  return (
    <TimelinePanel
      audioSrc={`${corte}.flac`}
      waveformPeaksSrc={`picos-${corte}`}
      audioOffsetSec={40}
      inicioSeg={60}
      fimSeg={130}
      desvios={[{ inicio_hms: '00:01:10', fim_hms: '00:01:14', categoria: 'silencio' } as unknown as Desvio]}
      currentTime={60}
      playbackRate={1}
      onSeek={(t: number) => void buscas.push(t)}
      onChangeDesvio={(...args: unknown[]) => void edicoes.push(args)}
      onChangeSpeed={() => undefined}
    />
  );
}

let limpar: (() => Promise<void>) | null = null;
let corpo: No;
const textos = () => corpo.textContent;

beforeEach(() => {
  for (const lista of [h.ondas, h.regioes, buscas, edicoes]) lista.length = 0;
  h.picos = {};
  vi.stubGlobal('requestAnimationFrame', () => 0);
  vi.stubGlobal('cancelAnimationFrame', () => undefined);
  vi.stubGlobal('getComputedStyle', () => ({ getPropertyValue: () => '' }));
});

afterEach(async () => {
  await limpar?.();
  limpar = null;
  vi.unstubAllGlobals();
});

async function abrir() {
  const tela = montarComFoco(<Tela />);
  limpar = tela.limpar;
  corpo = tela.documento.body;
  await assentar();
}

describe('o áudio começa em 40 s da live', () => {
  it('clicar na onda busca o instante da live, e não o do áudio', async () => {
    await abrir();
    ondas[0].emitir('interaction', 30.5);
    expect(buscas).toEqual([70.5]);
  });

  it('mexer num trecho grava os tempos da live, com milissegundos', async () => {
    await abrir();
    h.regioes[0].emitir('region-updated', { id: 'desvio-0', start: 31.25, end: 36.5 });
    expect(edicoes).toEqual([[0, '00:01:11.250', '00:01:16.500']]);
  });

  it('a moldura do corte não é um trecho: mexer nela não edita nada', async () => {
    await abrir();
    h.regioes[0].emitir('region-updated', { id: 'corte-principal', start: 1, end: 2 });
    expect(edicoes).toEqual([]);
  });
});

it('os trechos nascem presos ao mouse: para eles, a onda não rola', async () => {
  await abrir();
  const regiao = { wavesurfer: { getScroll: () => 500 }, _onUpdate: () => undefined };
  h.regioes[0].emitir('region-initialized', regiao);
  expect(regiao.wavesurfer.getScroll()).toBe(0);
});

describe('o carregamento', () => {
  it('desenha com os picos e a duração do backend', async () => {
    await abrir();
    h.picos['picos-c1'].entregar(PICOS);
    await assentar();
    expect(ondas[0].cargas).toEqual([['c1.flac', [PICOS.peaks], 120]]);
  });

  it('sem os picos, decodifica o áudio', async () => {
    await abrir();
    h.picos['picos-c1'].falhar();
    await assentar();
    expect(ondas[0].cargas).toEqual([['c1.flac']]);
  });

  it('áudio com erro não deixa a tela carregando para sempre', async () => {
    await abrir();
    expect(textos()).toContain('carregando áudio');
    ondas[0].emitir('error', new Error('404'));
    await assentar();
    expect(textos()).not.toContain('carregando áudio');
  });
});

const achar = (serve: (no: No) => boolean, no: No = corpo): No | undefined =>
  serve(no) ? no : no.childNodes.map((filho) => achar(serve, filho)).find(Boolean);

it('o zoom estica a mesma onda, sem recarregar o áudio', async () => {
  await abrir();
  h.picos['picos-c1'].entregar(PICOS);
  ondas[0].emitir('ready');
  await assentar();
  const menu = achar((no) => no.getAttribute('aria-label') === 'Ferramentas avançadas')!;
  Object.assign(menu, { getBoundingClientRect: () => ({ left: 0, right: 40, top: 0, bottom: 20 }) });
  clicar(menu);
  await assentar();
  clicar(achar((no) => no.tagName === 'BUTTON' && no.textContent.includes('Aumentar zoom'))!);
  await assentar();

  expect(ondas[0].zooms.at(-1)).toBe(75);
  expect([ondas.length, ondas[0].cargas.length]).toEqual([1, 1]);
});

describe('trocar de corte e sair', () => {
  it.each(['chegam', 'falham'])('os picos do corte anterior que %s depois da troca não carregam onda nenhuma', async (como) => {
    await abrir();
    abrirCorte('c2');
    await assentar();
    if (como === 'chegam') h.picos['picos-c1'].entregar(PICOS);
    else h.picos['picos-c1'].falhar();
    h.picos['picos-c2'].entregar(PICOS);
    await assentar();

    expect(ondas.map((o) => o.destruida)).toEqual([1, 0]);
    expect(ondas.map((o) => o.cargas.length)).toEqual([0, 1]);
    expect(ondas[1].cargas[0][0]).toBe('c2.flac');
  });

  it('sair do editor destrói a onda', async () => {
    await abrir();
    await limpar!();
    limpar = null;
    expect(ondas.map((o) => o.destruida)).toEqual([1]);
  });
});
