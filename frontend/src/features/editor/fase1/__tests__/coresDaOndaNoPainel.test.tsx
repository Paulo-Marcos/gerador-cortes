import { useState, type ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { TEMAS } from '@/styles/__tests__/pilhaSobreAurora';
import type { Desvio } from '@/types/models';
import { useUpgradeTheme, type Preferencia } from '@/lib/tema';
import { assentar } from '../../__tests__/domMinimo';
import { montarComFoco } from '../../__tests__/domComFoco';

// A ligação das cores com a onda de verdade do painel: o que o canvas mostra ao abrir, ao editar, ao
// arrastar, ao tocar, ao rolar, ao trocar de corte e ao trocar o tema. O wavesurfer é falso, com canvas
// que guardam a cor de cada segundo; as cores saem do `tokens.css` do tema ligado.

type Ouvinte = (...args: unknown[]) => void;
type Elemento = { style: Record<string, string>; atributos: Map<string, string> };
type Regiao = { id: string; start: number; end: number; element: Elemento };
type CanvasFalso = { segundos: string[] };

const DURACAO = 120;

const h = vi.hoisted(() => {
  const emissor = () => {
    const ouvintes = new Map<string, ((...args: unknown[]) => void)[]>();
    return {
      on: (evento: string, ouvinte: (...args: unknown[]) => void) => void ouvintes.set(evento, [...(ouvintes.get(evento) ?? []), ouvinte]),
      emitir: (evento: string, ...args: unknown[]) => ouvintes.get(evento)?.forEach((ouvinte) => ouvinte(...args)),
    };
  };
  return { emissor, ondas: [] as unknown[], plugins: [] as unknown[] };
});

type Onda = { emitir: Ouvinte; opcoes: Record<string, string>; canvases: CanvasFalso[]; camadas: Record<string, Elemento>; novoCanvas: (de: number, ate: number) => CanvasFalso; naFrente: { style: { cssText: string }; filhos: { style: { cssText: string } }[] }[] };
type Plugin = { emitir: Ouvinte; vivas: Regiao[] };
const onda = () => h.ondas.at(-1) as Onda;
const plugin = () => h.plugins.at(-1) as Plugin;

vi.mock('wavesurfer.js/dist/plugins/regions.esm.js', () => ({
  default: {
    create: () => {
      const { on, emitir } = h.emissor();
      const p = {
        on,
        emitir,
        vivas: [] as Regiao[],
        getRegions: () => p.vivas,
        clearRegions: () => void (p.vivas = []),
        addRegion: (opcoes: Omit<Regiao, 'element'>) => {
          const atributos = new Map<string, string>();
          const element = {
            style: {},
            title: '',
            atributos,
            setAttribute: (k: string, v: string) => void atributos.set(k, v),
            getAttribute: (k: string) => atributos.get(k) ?? null,
            toggleAttribute: () => undefined,
            querySelectorAll: () => [],
          };
          const regiao = { ...opcoes, element };
          p.vivas.push(regiao);
          emitir('region-created', regiao);
          return regiao;
        },
      };
      h.plugins.push(p);
      return p;
    },
  },
}));

vi.mock('wavesurfer.js', () => ({
  default: {
    create: (opcoes: Record<string, string> & { container: object }) => {
      const { on, emitir } = h.emissor();
      const canvases: CanvasFalso[] = [];
      const camada = (): Elemento => ({ style: {}, atributos: new Map() });
      const camadas: Record<string, Elemento> = { '.canvases': camada(), '.progress': camada(), '[part="regions-container"]': camada() };
      const naFrente: unknown[] = [];
      const wrapper = {
        clientWidth: DURACAO,
        querySelectorAll: () => canvases,
        querySelector: () => naFrente[0] ?? null,
        appendChild: (no: unknown) => naFrente.push(no),
      };
      const cursor = { isConnected: true, style: {}, querySelector: () => ({ textContent: '' }), appendChild: () => undefined };
      const partes: Record<string, unknown> = { ...camadas, '.wrapper': wrapper, '.cursor': cursor };
      Object.defineProperty(opcoes.container, 'firstElementChild', {
        configurable: true,
        value: { shadowRoot: { querySelector: (seletor: string) => partes[seletor] ?? null } },
      });
      // Um pixel por segundo: a posição no canvas é o próprio tempo.
      const novoCanvas = (de: number, ate: number) => {
        const segundos: string[] = Array(DURACAO).fill('sem pintura');
        const ctx = {
          fillStyle: '',
          globalCompositeOperation: '',
          fillRect(x: number, _y: number, w: number) {
            for (let i = x; i < x + w; i++) segundos[de + i] = this.fillStyle;
          },
        };
        const canvas = { segundos, width: ate - de, height: 1, style: { left: `${de}px`, width: `${ate - de}px` }, getContext: () => ctx };
        canvases.push(canvas);
        return canvas;
      };
      novoCanvas(0, DURACAO); // a tocar
      novoCanvas(0, DURACAO); // o já tocado, que o wavesurfer desenha à parte
      h.ondas.push({ emitir, opcoes, canvases, camadas, novoCanvas, naFrente });
      return {
        on,
        registerPlugin: () => undefined,
        setVolume: () => undefined,
        load: async () => undefined,
        zoom: () => undefined,
        getDuration: () => DURACAO,
        destroy: () => undefined,
      };
    },
  },
}));

vi.mock('@/lib/api', async (original) => ({
  ...(await original<typeof import('@/lib/api')>()),
  fetchWaveformPeaks: async () => ({ peaks: [0], duration_sec: DURACAO }),
}));
vi.mock('@/components/ui/tooltip', () => ({ Tooltip: ({ children }: { children: ReactNode }) => children }));

const { TimelinePanel } = await import('../TimelinePanel');

const trecho = (inicio: string, fim: string, extra: Partial<Desvio> = {}) =>
  ({ inicio_hms: inicio, fim_hms: fim, categoria: 'tangente', origem: 'claude', ...extra }) as Desvio;

const DA_IA = trecho('00:00:40', '00:00:50');
const SEU = trecho('00:01:00', '00:01:10', { origem: 'manual' });

type Estado = { desvios: Desvio[]; inicio: number; fim: number; audio: string };
let mudar: (novo: Partial<Estado>) => void;
let trocarTema: (tema: Preferencia) => void;

function Tela() {
  const [estado, setEstado] = useState<Estado>({ desvios: [DA_IA, SEU], inicio: 30, fim: 90, audio: 'a.mp3' });
  mudar = (novo) => setEstado((atual) => ({ ...atual, ...novo }));
  trocarTema = useUpgradeTheme().setTheme;
  return (
    <TimelinePanel
      audioSrc={estado.audio}
      waveformPeaksSrc="picos"
      inicioSeg={estado.inicio}
      fimSeg={estado.fim}
      desvios={estado.desvios}
      currentTime={45}
      playbackRate={1}
      onSeek={() => undefined}
      onChangeSpeed={() => undefined}
    />
  );
}

let temaLigado: keyof typeof TEMAS = 'escuro';
let limpar: (() => Promise<void>) | null = null;

const hex = (token: string, tema = temaLigado) =>
  `#${TEMAS[tema].cor(token.replace('--cc-', '')).slice(0, 3).map((n) => n.toString(16).padStart(2, '0')).join('')}`;
const cores = (tema = temaLigado) => ({ fica: hex('onda', tema), ia: hex('onda-sai', tema), voce: hex('onda-voce', tema), fora: hex('onda-fora', tema) });

/** O que a onda mostra em instantes de cada estado: fora, fica, o da IA, o seu e fora de novo. */
const naOnda = (canvas = onda().canvases[0]) => [10, 35, 45, 65, 100].map((s) => canvas.segundos[s]);

async function abrir() {
  const tela = montarComFoco(<Tela />);
  limpar = tela.limpar;
  Object.assign(tela.documento, {
    querySelector: () => null,
    documentElement: {
      setAttribute: (_: string, tema: string) => void (temaLigado = ({ dark: 'escuro', light: 'claro', cinza: 'cinza' } as const)[tema as 'dark']),
    },
  });
  await assentar();
  const criar = tela.documento.createElement.bind(tela.documento);
  tela.documento.createElement = (tag: string) => {
    const filhos: unknown[] = [];
    return Object.assign(criar(tag), { filhos, replaceChildren: (...novos: unknown[]) => void filhos.splice(0, Infinity, ...novos) });
  };
  onda().emitir('ready');
  await assentar();
}

beforeEach(() => {
  temaLigado = 'escuro';
  h.ondas.length = 0;
  h.plugins.length = 0;
  vi.stubGlobal('requestAnimationFrame', () => 0);
  vi.stubGlobal('cancelAnimationFrame', () => undefined);
  vi.stubGlobal('getComputedStyle', () => ({ getPropertyValue: (token: string) => (token.startsWith('--cc-') ? hex(token) : '') }));
});

afterEach(async () => {
  trocarTema('dark');
  await assentar();
  await limpar?.();
  limpar = null;
  vi.unstubAllGlobals();
});

describe('a onda do Bruto na cor de cada estado', () => {
  it('ao abrir: fora, fica, sai pela IA e sai ajustado por você, cada um na sua cor', async () => {
    await abrir();
    const { fora, fica, ia, voce } = cores();
    expect(naOnda()).toEqual([fora, fica, ia, voce, fora]);
    expect(new Set(naOnda()).size).toBe(4);
  });

  it('o pedaço já tocado leva as mesmas cores, na força menor', async () => {
    await abrir();
    expect(naOnda(onda().canvases[1])).toEqual(naOnda());
    expect(onda().opcoes.waveColor).toBe(hex('onda'));
    expect(onda().opcoes.progressColor).toBe(`color-mix(in oklab, ${hex('onda')} 60%, transparent)`);
  });

  it('editar os trechos repinta: o que deixou de sair volta à cor do que fica', async () => {
    await abrir();
    mudar({ desvios: [SEU] });
    await assentar();
    expect(naOnda()[2]).toBe(cores().fica);
  });

  it('mexer no início e no fim do corte repinta o que ficou de fora', async () => {
    await abrir();
    mudar({ inicio: 5, fim: 110 });
    await assentar();
    expect([naOnda()[0], naOnda()[4]]).toEqual([cores().fica, cores().fica]);
  });

  it('durante o arrasto de uma borda, a onda acompanha o trecho antes de soltar', async () => {
    await abrir();
    const arrastado = plugin().vivas.find((r) => r.id === 'desvio-0')!;
    arrastado.end = 55;
    expect(onda().canvases[0].segundos[53]).toBe(cores().fica);
    plugin().emitir('region-update', arrastado, 'end');
    await assentar();
    expect(onda().canvases[0].segundos[53]).toBe(cores().ia);
  });

  it.each(['scroll', 'redrawcomplete'])('o canvas que nasce no %s sai pintado', async (evento) => {
    await abrir();
    const novo = onda().novoCanvas(40, 70);
    onda().emitir(evento);
    await assentar();
    expect([novo.segundos[45], novo.segundos[55], novo.segundos[65]]).toEqual([cores().ia, cores().fica, cores().voce]);
  });

  it('outro corte, com outro áudio: a onda nova nasce pintada com os trechos dele', async () => {
    await abrir();
    mudar({ audio: 'b.mp3', desvios: [], inicio: 60, fim: 118 });
    await assentar();
    expect(h.ondas).toHaveLength(2);
    onda().emitir('ready');
    await assentar();
    const { fora, fica } = cores();
    expect(naOnda()).toEqual([fora, fora, fora, fica, fica]);
  });

  it.each([['light', 'claro'], ['cinza', 'cinza']] as const)('trocar o tema para %s com o editor aberto repinta a onda', async (tema, nome) => {
    await abrir();
    trocarTema(tema);
    await assentar();
    const { fora, fica, ia, voce } = cores(nome);
    expect(naOnda()).toEqual([fora, fica, ia, voce, fora]);
    expect(naOnda()[0]).not.toBe(cores('escuro').fora);
  });

  it('o trecho dentro de outro ganha contorno na frente da onda, e o perde ao sair da lista', async () => {
    await abrir();
    expect(onda().naFrente).toEqual([]);
    mudar({ desvios: [DA_IA, trecho('00:00:42', '00:00:45'), SEU] });
    await assentar();
    const [camada] = onda().naFrente;
    expect(camada.style.cssText).toContain('z-index:4');
    expect(camada.style.cssText).toContain('pointer-events:none');
    expect(camada.filhos.map((c) => c.style.cssText)).toEqual([expect.stringContaining('left:35%;width:2.5%')]);
    expect(naOnda()[2]).toBe(cores().ia);

    mudar({ desvios: [DA_IA, SEU] });
    await assentar();
    expect(onda().naFrente).toHaveLength(1);
    expect(camada.filhos).toEqual([]);
  });

  it('a agulha acompanha o tema pelo CSS', async () => {
    await abrir();
    expect(onda().opcoes.cursorColor).toBe('var(--cc-foco)');
  });

  it('a onda passa na frente do véu e atrás do alerta (4) e da agulha (5)', async () => {
    await abrir();
    const { camadas } = onda();
    expect(camadas['[part="regions-container"]'].style.zIndex).toBe('auto');
    expect(camadas['.canvases'].style).toMatchObject({ position: 'relative', zIndex: '3' });
    expect(camadas['.progress'].style.zIndex).toBe('3');
    for (const r of plugin().vivas.filter((v) => v.id.startsWith('desvio-'))) expect(Number(r.element.style.zIndex)).toBeLessThan(3);
  });
});
