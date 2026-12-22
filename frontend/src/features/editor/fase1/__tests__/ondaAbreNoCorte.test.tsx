import { createRef, useState, type ReactNode, type RefObject } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { PlayerHandle } from '@/hooks/useVideoPlayer';
import { assentar } from '../../__tests__/domMinimo';
import { montarComFoco } from '../../__tests__/domComFoco';

// Ao abrir o editor, a onda às vezes ficava rolada no começo do áudio, e não no corte. Ela
// só rolava ao ver o vídeo SALTAR, comparando um quadro com o anterior. Se o vídeo já
// estava no corte quando a onda ficava pronta, o salto tinha passado, e ela ficava no
// zero. O painel de verdade monta com um wavesurfer falso, e o teste escolhe a ordem.

type Rolagem = { scrollLeft: number; scrollWidth: number; clientWidth: number };
const h = vi.hoisted(() => ({ ondas: [] as { ficarPronta: () => void; rolagem: Rolagem }[] }));

vi.mock('wavesurfer.js/dist/plugins/regions.esm.js', () => ({
  default: { create: () => ({ on: () => undefined, clearRegions: () => undefined, addRegion: () => ({}), getRegions: () => [] }) },
}));

vi.mock('wavesurfer.js', () => ({
  default: {
    create: ({ container }: { container: object }) => {
      const cursor = { isConnected: true, style: { left: '' }, querySelector: () => ({ textContent: '' }), appendChild: () => undefined };
      const rolagem: Rolagem = { scrollLeft: 0, scrollWidth: 20_000, clientWidth: 1000 };
      const partes: Record<string, object> = { '.cursor': cursor, '.scroll': rolagem };
      Object.defineProperty(container, 'firstElementChild', {
        configurable: true,
        value: { shadowRoot: { querySelector: (seletor: string) => partes[seletor] ?? null } },
      });
      const ouvintes = new Map<string, () => void>();
      h.ondas.push({ ficarPronta: () => ouvintes.get('ready')?.(), rolagem });
      return {
        on: (evento: string, ouvinte: () => void) => ouvintes.set(evento, ouvinte),
        registerPlugin: () => undefined,
        setVolume: () => undefined,
        load: async () => undefined,
        zoom: () => undefined,
        getDuration: () => 400,
        destroy: () => undefined,
      };
    },
  },
}));

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  fetchWaveformPeaks: async () => ({ peaks: [0], duration_sec: 400 }),
}));
vi.mock('@/components/ui/tooltip', () => ({ Tooltip: ({ children }: { children: ReactNode }) => children }));

const { TimelinePanel } = await import('../TimelinePanel');

const INICIO = 150;
/** O instante no meio da vista: 50 px por segundo, com 1000 px de largura. */
const centradaEm = (seg: number) => seg * 50 - 500;

const video = { tempo: 0, tocando: false };
let trocarAudio: (src: string) => void;
let quadros: (() => void)[] = [];
let limpar: (() => Promise<void>) | null = null;

function rodarUmQuadro() {
  const daVez = quadros;
  quadros = [];
  daVez.forEach((quadro) => quadro());
}

const playerRef = createRef() as RefObject<PlayerHandle | null>;
playerRef.current = { getCurrentTime: () => video.tempo, isPlaying: () => video.tocando } as PlayerHandle;

function Tela() {
  const [audio, setAudio] = useState('a.mp3');
  trocarAudio = setAudio;
  return (
    <TimelinePanel
      audioSrc={audio}
      waveformPeaksSrc="picos"
      inicioSeg={INICIO}
      fimSeg={270}
      desvios={[]}
      currentTime={INICIO}
      playbackRate={1}
      playerRef={playerRef}
      onSeek={() => undefined}
      onChangeSpeed={() => undefined}
    />
  );
}

async function abrirOEditor() {
  limpar = montarComFoco(<Tela />).limpar;
  await assentar();
  rodarUmQuadro();
}

function ondaFicaPronta() {
  h.ondas.at(-1)!.ficarPronta();
  rodarUmQuadro();
}

const rolagem = () => h.ondas.at(-1)!.rolagem;

beforeEach(() => {
  quadros = [];
  h.ondas.length = 0;
  Object.assign(video, { tempo: 0, tocando: false });
  vi.stubGlobal('requestAnimationFrame', (quadro: () => void) => quadros.push(quadro));
  vi.stubGlobal('cancelAnimationFrame', () => undefined);
  vi.stubGlobal('getComputedStyle', () => ({ getPropertyValue: () => '' }));
});

afterEach(async () => {
  await limpar?.();
  limpar = null;
  vi.unstubAllGlobals();
});

describe('a onda abre no corte, em qualquer ordem', () => {
  it('vídeo pronto antes da onda: ela já aparece no início do corte', async () => {
    await abrirOEditor();
    video.tempo = INICIO;
    rodarUmQuadro();
    ondaFicaPronta();

    expect(rolagem().scrollLeft).toBe(centradaEm(INICIO));
  });

  it('onda pronta antes do vídeo: ela acompanha o salto dele para o corte', async () => {
    await abrirOEditor();
    ondaFicaPronta();
    video.tempo = INICIO;
    rodarUmQuadro();

    expect(rolagem().scrollLeft).toBe(centradaEm(INICIO));
  });

  it('onda recarregada com o vídeo parado: a nova volta ao instante do vídeo', async () => {
    await abrirOEditor();
    ondaFicaPronta();
    video.tempo = 200;
    rodarUmQuadro();

    trocarAudio('b.mp3');
    await assentar();
    ondaFicaPronta();

    expect(h.ondas).toHaveLength(2);
    expect(rolagem().scrollLeft).toBe(centradaEm(200));
  });
});

describe('depois de aberta, a onda só rola quando precisa', () => {
  async function abertaNoCorte() {
    await abrirOEditor();
    video.tempo = INICIO;
    ondaFicaPronta();
  }

  it('com o vídeo parado, a rolagem que o operador fez fica onde ele deixou', async () => {
    await abertaNoCorte();
    rolagem().scrollLeft = 12_000;
    rodarUmQuadro();
    rodarUmQuadro();

    expect(rolagem().scrollLeft).toBe(12_000);
  });

  it('tocando, ela espera a agulha chegar à beira da vista para rolar', async () => {
    await abertaNoCorte();
    video.tocando = true;
    video.tempo = INICIO + 0.5;
    rodarUmQuadro();
    expect(rolagem().scrollLeft).toBe(centradaEm(INICIO));

    rolagem().scrollLeft = 0;
    rodarUmQuadro();
    expect(rolagem().scrollLeft).toBeCloseTo(centradaEm(INICIO + 0.5));
  });
});
