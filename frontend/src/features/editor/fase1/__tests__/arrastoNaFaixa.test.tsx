import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '../../__tests__/domMinimo';
import { montarComFoco, type No } from '../../__tests__/domComFoco';

// #567: `arrastoDaOnda.d1159` testa o gesto isolado; aqui, a ligação dele com a faixa. Com
// o modo ponteiro desligado, uma camada sobre a onda recebe o arrasto; com ele ligado, ela
// não existe, para o clique chegar à onda.

type Gesto = 'onPointerDown' | 'onPointerMove' | 'onPointerUp' | 'onPointerCancel';

const rolagens = vi.hoisted(() => [] as number[]);

vi.mock('wavesurfer.js/dist/plugins/regions.esm.js', () => ({
  default: { create: () => ({ on: () => undefined, clearRegions: () => undefined, addRegion: () => ({}), getRegions: () => [] }) },
}));
vi.mock('wavesurfer.js', () => ({
  default: {
    create: () => ({
      on: () => () => undefined,
      registerPlugin: () => undefined,
      setVolume: () => undefined,
      load: async () => undefined,
      getScroll: () => 300,
      setScroll: (px: number) => rolagens.push(px),
      destroy: () => undefined,
    }),
  },
}));
vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  fetchWaveformPeaks: async () => ({ peaks: [0], duration_sec: 120 }),
}));
vi.mock('@/components/ui/tooltip', () => ({ Tooltip: ({ children }: { children: ReactNode }) => children }));

let limpar: (() => Promise<void>) | null = null;

/** Abre o painel e devolve as camadas da área da onda: a própria onda e, se houver, a do arrasto. */
async function abrirAFaixa(pointer: boolean) {
  const { TimelinePanel } = await import('../TimelinePanel');
  const tela = montarComFoco(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <TimelinePanel
        corteId="c1"
        audioSrc="a.mp3"
        waveformPeaksSrc="picos"
        audioOffsetSec={90}
        inicioSeg={100}
        fimSeg={200}
        desvios={[]}
        currentTime={120}
        playbackRate={1}
        pointer={pointer}
        onSeek={() => undefined}
        onChangeSpeed={() => undefined}
      />
    </QueryClientProvider>,
  );
  limpar = tela.limpar;
  await assentar();
  const onda = tela.documento.body.achar((no) => (no.getAttribute('class') ?? '').includes('onda-com-foco'))!;
  return onda.parentNode!.childNodes;
}

/** Faz o gesto como o React ouviria: pela prop do nó desenhado. */
async function gesto(no: No, nome: Gesto, clientX: number) {
  const chave = Object.keys(no).find((k) => k.startsWith('__reactProps$'))!;
  const props = (no as unknown as Record<string, Partial<Record<Gesto, (e: unknown) => void>>>)[chave];
  const alvo = { setPointerCapture: () => undefined, releasePointerCapture: () => undefined };
  props[nome]?.({ clientX, button: 0, pointerId: 1, currentTarget: alvo });
  await assentar();
}

beforeEach(() => {
  rolagens.length = 0;
  vi.stubGlobal('requestAnimationFrame', () => 0);
  vi.stubGlobal('cancelAnimationFrame', () => undefined);
  vi.stubGlobal('getComputedStyle', () => ({ getPropertyValue: () => '' }));
  vi.stubGlobal('fetch', async () => new Response('{}', { status: 404, headers: { 'Content-Type': 'application/json' } }));
});

afterEach(async () => {
  await limpar?.();
  limpar = null;
  vi.unstubAllGlobals();
});

describe('o arrasto da onda na faixa (#567)', () => {
  it.each(['onPointerUp', 'onPointerCancel'] as const)(
    'com o modo ponteiro desligado, arrastar rola a onda, e %s encerra o arrasto',
    async (fim) => {
      const [, camada] = await abrirAFaixa(false);

      await gesto(camada, 'onPointerDown', 500);
      await gesto(camada, 'onPointerMove', 420);
      expect(rolagens).toEqual([380]);

      await gesto(camada, fim, 420);
      await gesto(camada, 'onPointerMove', 100);
      expect(rolagens).toEqual([380]);
    },
  );

  it('com o modo ponteiro ligado, nada cobre a onda e o clique chega a ela', async () => {
    expect(await abrirAFaixa(true)).toHaveLength(1);
  });
});
