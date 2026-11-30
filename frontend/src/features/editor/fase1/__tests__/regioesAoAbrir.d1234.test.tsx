import type { ReactNode } from 'react';
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Desvio } from '@/types/models';
import { assentar } from '../../__tests__/domMinimo';
import { montarComFoco } from '../../__tests__/domComFoco';

// D-1234: ao abrir o Editor, o redesenho do painel chamava o `drawRegions` antes do
// "ready" da onda. Sem duração, o plugin de regiões aperta início e fim em 0 e só
// guarda a região depois do "ready", por cima das certas: um tracinho na borda
// esquerda. O defeito mora na ordem entre o painel e o plugin, então aqui o plugin
// de regiões e o emissor de eventos são os DE VERDADE; só o núcleo da onda é falso,
// com a duração em 0 até o "ready", como o `<audio>` ainda sem carregar.

type Regiao = { id: string; start: number; end: number; element: { style: Record<string, string> } };
type PluginDeRegioes = { _init: (onda: unknown) => void; getRegions: () => Regiao[] };

const h = vi.hoisted(() => ({
  ondas: [] as { ficarPronta: () => void; plugin: () => unknown }[],
}));

vi.mock('wavesurfer.js', async () => {
  const { default: Emissor } = await vi.importActual<{
    default: new () => { emit: (evento: string, ...args: unknown[]) => void };
  }>('wavesurfer.js/dist/event-emitter.js');
  class OndaFalsa extends Emissor {
    private duracao = 0;
    private registrado: PluginDeRegioes | null = null;
    registerPlugin(plugin: PluginDeRegioes) {
      this.registrado = plugin;
      plugin._init(this);
    }
    ficarPronta() {
      this.duracao = 120;
      this.emit('ready', this.duracao);
    }
    plugin() {
      return this.registrado;
    }
    getDuration() {
      return this.duracao;
    }
    getDecodedData() {
      return undefined;
    }
    getWrapper() {
      return document.createElement('div');
    }
    getWidth() {
      return 800;
    }
    getScroll() {
      return 0;
    }
    setVolume() {}
    zoom() {}
    destroy() {}
    async load() {}
  }
  return {
    default: {
      create: () => {
        const onda = new OndaFalsa();
        h.ondas.push(onda);
        return onda;
      },
    },
  };
});

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  fetchWaveformPeaks: async () => ({ peaks: [0], duration_sec: 120 }),
}));
vi.mock('@/components/ui/tooltip', () => ({ Tooltip: ({ children }: { children: ReactNode }) => children }));

const { TimelinePanel } = await import('../TimelinePanel');

const desvio = (inicio: string, fim: string) => ({ inicio_hms: inicio, fim_hms: fim, categoria: 'silencio' }) as unknown as Desvio;

const AO_ABRIR = [desvio('00:00:42', '00:00:48'), desvio('00:01:00', '00:01:12')];
const EDITADOS = [desvio('00:00:42', '00:00:54'), desvio('00:01:00', '00:01:12')];

const regioes = () => (h.ondas.at(-1)!.plugin() as PluginDeRegioes).getRegions();
/** O que a onda mostra: cada região guardada pelo plugin e onde ela foi posta. */
const naOnda = () => regioes().map((r) => [r.id, r.start, r.end, pct(r.element.style.left), pct(r.element.style.right)]);
const pct = (css: string) => Math.round(Number.parseFloat(css));

const CERTAS = [
  ['corte-principal', 30, 90, 25, 25],
  ['desvio-0', 42, 48, 35, 60],
  ['desvio-1', 60, 72, 50, 40],
];

let quadros: (() => void)[] = [];
function rodarUmQuadro() {
  const daVez = quadros;
  quadros = [];
  daVez.forEach((quadro) => quadro());
}

let editar: (desvios: Desvio[]) => void;

function Tela() {
  const [desvios, setDesvios] = useState(AO_ABRIR);
  editar = setDesvios;
  return (
    <TimelinePanel
      audioSrc="a.mp3"
      waveformPeaksSrc="picos"
      inicioSeg={30}
      fimSeg={90}
      desvios={desvios}
      currentTime={45}
      playbackRate={1}
      onSeek={() => undefined}
      onChangeSpeed={() => undefined}
    />
  );
}

let limpar: (() => Promise<void>) | null = null;

/** Abre o painel e deixa os efeitos rodarem, com a onda ainda sem o "ready". */
async function abrirOEditor() {
  const tela = montarComFoco(<Tela />);
  limpar = tela.limpar;
  const criar = tela.documento.createElement.bind(tela.documento);
  // O que o plugin e a agulha pedem de um elemento além do DOM mínimo.
  tela.documento.createElement = (tag: string) => {
    const no = criar(tag);
    return Object.assign(no, { toggleAttribute: () => undefined, remove: () => void no.parentNode?.removeChild(no) });
  };
  await assentar();
}

async function ondaFicaPronta() {
  h.ondas.at(-1)!.ficarPronta();
  rodarUmQuadro();
  await assentar();
}

beforeEach(() => {
  quadros = [];
  h.ondas.length = 0;
  vi.stubGlobal('requestAnimationFrame', (quadro: () => void) => quadros.push(quadro));
  vi.stubGlobal('cancelAnimationFrame', () => undefined);
  vi.stubGlobal('getComputedStyle', () => ({ getPropertyValue: () => '' }));
  vi.stubGlobal('matchMedia', () => ({ matches: false }));
});

afterEach(async () => {
  await limpar?.();
  limpar = null;
  vi.unstubAllGlobals();
});

describe('as regiões da onda ao abrir o Editor (D-1234)', () => {
  it('depois do "ready" não sobra região de largura zero, e há só as certas', async () => {
    await abrirOEditor();
    await ondaFicaPronta();

    expect(regioes().filter((r) => r.end <= r.start).map((r) => r.id)).toEqual([]);
    expect(naOnda()).toEqual(CERTAS);
  });

  it('o que mudou enquanto a onda carregava entra no desenho do "ready"', async () => {
    await abrirOEditor();
    editar(EDITADOS);
    await assentar();
    await ondaFicaPronta();

    expect(naOnda()).toEqual([CERTAS[0], ['desvio-0', 42, 54, 35, 55], CERTAS[2]]);
  });

  it('com a onda pronta, editar segue redesenhando na hora', async () => {
    await abrirOEditor();
    await ondaFicaPronta();

    editar(EDITADOS);
    await assentar();

    expect(regioes().map((r) => [r.id, r.start, r.end])).toEqual([
      ['corte-principal', 30, 90],
      ['desvio-0', 42, 54],
      ['desvio-1', 60, 72],
    ]);
  });
});
