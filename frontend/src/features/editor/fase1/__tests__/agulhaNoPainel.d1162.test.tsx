import type { ReactNode } from 'react';
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Desvio } from '@/types/models';
import { assentar } from '../../__tests__/domMinimo';
import { montarComFoco } from '../../__tests__/domComFoco';
import { CONTORNO_SOB_AGULHA } from '../agulhaDaOnda';

// D-1162 (achado 2 da auditoria do PR #413, rodada 2): o contorno de aviso do trecho
// sob a agulha tem de sobreviver ao redesenho das regiões. O `drawRegions` já é
// testado sozinho; sem isto, tirar o índice das DUAS chamadas do TimelinePanel
// deixava a suíte inteira verde. Aqui o painel de verdade monta, com um wavesurfer
// falso, e o quadro roda quando o teste manda.

type Elemento = { style: Record<string, string>; title: string; setAttribute: () => void; toggleAttribute: () => void };
type Regiao = { id: string; element: Elemento };

const h = vi.hoisted(() => ({
  ondas: [] as { emitir: (evento: string) => void }[],
  regioes: [] as { getRegions: () => unknown[] }[],
}));

vi.mock('wavesurfer.js/dist/plugins/regions.esm.js', () => ({
  default: {
    create: () => {
      let vivas: unknown[] = [];
      const plugin = {
        on: () => undefined,
        clearRegions: () => {
          vivas = [];
        },
        addRegion: (opcoes: { id: string }) => {
          const element = { style: {}, title: '', setAttribute: () => undefined, toggleAttribute: () => undefined };
          const regiao = { ...opcoes, element };
          vivas.push(regiao);
          return regiao;
        },
        getRegions: () => vivas,
      };
      h.regioes.push(plugin);
      return plugin;
    },
  },
}));

vi.mock('wavesurfer.js', () => ({
  default: {
    create: ({ container }: { container: object }) => {
      const rotulo = { textContent: '' };
      const cursor = { isConnected: true, style: { left: '' }, querySelector: () => rotulo, appendChild: () => undefined };
      Object.defineProperty(container, 'firstElementChild', {
        configurable: true,
        value: { shadowRoot: { querySelector: (seletor: string) => (seletor === '.cursor' ? cursor : null) } },
      });
      const ouvintes = new Map<string, () => void>();
      h.ondas.push({ emitir: (evento) => ouvintes.get(evento)?.() });
      return {
        on: (evento: string, ouvinte: () => void) => ouvintes.set(evento, ouvinte),
        registerPlugin: () => undefined,
        setVolume: () => undefined,
        load: async () => undefined,
        zoom: () => undefined,
        getDuration: () => 120,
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

const { TimelinePanel } = await import('../TimelinePanel');

const desvio = (inicio: string, fim: string) => ({ inicio_hms: inicio, fim_hms: fim, categoria: 'silencio' }) as unknown as Desvio;

const ANTES = [desvio('00:00:10', '00:00:20'), desvio('00:00:40', '00:00:45')];
// A borda do primeiro foi arrastada: a agulha (12 s) segue dentro do mesmo trecho.
const DEPOIS = [desvio('00:00:10', '00:00:22'), desvio('00:00:40', '00:00:45')];

let quadros: (() => void)[] = [];
function rodarUmQuadro() {
  const daVez = quadros;
  quadros = [];
  daVez.forEach((quadro) => quadro());
}

const contornos = () => {
  const regioes = h.regioes.at(-1)!.getRegions() as Regiao[];
  return Object.fromEntries(regioes.map((r) => [r.id, r.element.style.outline ?? '']));
};

let mudar: (novo: { desvios?: Desvio[]; audio?: string }) => void;

function Tela() {
  const [estado, setEstado] = useState({ desvios: ANTES, audio: 'a.mp3' });
  mudar = (novo) => setEstado((atual) => ({ ...atual, ...novo }));
  return (
    <TimelinePanel
      audioSrc={estado.audio}
      waveformPeaksSrc="picos"
      inicioSeg={0}
      fimSeg={60}
      desvios={estado.desvios}
      currentTime={12}
      playbackRate={1}
      onSeek={() => undefined}
      onChangeSpeed={() => undefined}
    />
  );
}

let limpar: (() => Promise<void>) | null = null;

async function painelComAAgulhaNoPrimeiroTrecho() {
  const tela = montarComFoco(<Tela />);
  limpar = tela.limpar;
  await assentar();
  h.ondas.at(-1)!.emitir('ready');
  rodarUmQuadro();
  await assentar();
}

beforeEach(() => {
  quadros = [];
  h.ondas.length = 0;
  h.regioes.length = 0;
  vi.stubGlobal('requestAnimationFrame', (quadro: () => void) => quadros.push(quadro));
  vi.stubGlobal('cancelAnimationFrame', () => undefined);
  vi.stubGlobal('getComputedStyle', () => ({ getPropertyValue: () => '' }));
});

afterEach(async () => {
  await limpar?.();
  limpar = null;
  vi.unstubAllGlobals();
});

describe('o painel da linha do tempo mantém o contorno sob a agulha', () => {
  it('acende o trecho sob a agulha', async () => {
    await painelComAAgulhaNoPrimeiroTrecho();
    expect(contornos()).toMatchObject({ 'desvio-0': CONTORNO_SOB_AGULHA, 'desvio-1': '' });
  });

  it('depois de editar a borda, a região nova segue com o contorno, sem a agulha mudar de trecho', async () => {
    await painelComAAgulhaNoPrimeiroTrecho();
    const antes = h.regioes.at(-1)!.getRegions()[1];

    mudar({ desvios: DEPOIS });
    await assentar();
    rodarUmQuadro();

    expect(h.regioes.at(-1)!.getRegions()[1]).not.toBe(antes);
    expect(contornos()).toMatchObject({ 'desvio-0': CONTORNO_SOB_AGULHA, 'desvio-1': '' });
  });

  it('com a onda recriada (outro áudio), o desenho do "ready" já traz o contorno', async () => {
    await painelComAAgulhaNoPrimeiroTrecho();

    mudar({ audio: 'b.mp3' });
    await assentar();
    h.ondas.at(-1)!.emitir('ready');
    rodarUmQuadro();

    expect(h.ondas).toHaveLength(2);
    expect(contornos()).toMatchObject({ 'desvio-0': CONTORNO_SOB_AGULHA });
  });
});
