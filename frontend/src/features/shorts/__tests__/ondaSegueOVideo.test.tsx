import { useState, type RefObject } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/features/editor/__tests__/domMinimo';
import { clicar, montarComFoco, type No } from '@/features/editor/__tests__/domComFoco';
import type { ShortSugerido } from '../shortsApi';

// A agulha da régua andava com o `timeupdate`, umas quatro vezes por segundo: a 2,5× ficava
// atrás do som, e cada aviso atrasado parecia um salto e recentrava a onda. Aqui a régua de
// verdade roda sobre um wavesurfer falso, quadro a quadro, com o relógio na mão do teste.

const DURACAO = 400;
/** O wavesurfer arredonda a largura: 49,8 px por segundo, e não 50. */
const LARGURA = 49.8 * DURACAO;
const VISTA = 800;
const h = vi.hoisted(() => ({ ondas: [] as { partes: Record<string, unknown>; cargas: unknown[][] }[] }));

function estiloComVariaveis() {
  const valores: Record<string, string> = {};
  return {
    getPropertyValue: (nome: string) => valores[nome] ?? '',
    setProperty: (nome: string, valor: string) => void (valores[nome] = valor),
  };
}

vi.mock('wavesurfer.js/dist/plugins/regions.esm.js', () => ({
  default: { create: () => ({ on: () => undefined, clearRegions: () => undefined, addRegion: () => ({}), getRegions: () => [] }) },
}));
vi.mock('wavesurfer.js', () => ({
  default: {
    create: ({ container }: { container: object }) => {
      const partes: Record<string, unknown> = {
        '.cursor': { isConnected: true, style: { left: '' } },
        '.progress': { style: { width: '' } },
        '.canvases': { style: estiloComVariaveis() },
        '.scroll': { scrollLeft: 0, scrollWidth: LARGURA, clientWidth: VISTA },
      };
      const cargas: unknown[][] = [];
      h.ondas.push({ partes, cargas });
      Object.defineProperty(container, 'firstElementChild', {
        configurable: true,
        value: { shadowRoot: { querySelector: (seletor: string) => partes[seletor] ?? null } },
      });
      return {
        on: () => undefined,
        registerPlugin: () => undefined,
        setVolume: () => undefined,
        getDuration: () => DURACAO,
        getWidth: () => VISTA,
        load: async (...args: unknown[]) => void cargas.push(args),
        zoom: (px: number) => void ((partes['.scroll'] as Rolagem).scrollWidth = (px / 50) * LARGURA),
        destroy: () => undefined,
      };
    },
  },
}));

interface Rolagem { scrollLeft: number; scrollWidth: number; clientWidth: number }
const parte = <T,>(seletor: string) => h.ondas.at(-1)!.partes[seletor] as T;
const rolagem = () => parte<Rolagem>('.scroll');
const agulhaSeg = () => (Number.parseFloat(parte<{ style: { left: string } }>('.cursor').style.left) / 100) * DURACAO;
const noMeio = () => ((rolagem().scrollLeft + VISTA / 2) / rolagem().scrollWidth) * DURACAO;

const { ReguaDeOnda } = await import('../ReguaDeOnda');

const SHORT = { id: 's1', inicio_seg: 40, fim_seg: 70, status: 'sugerido', segmentos: [] } as unknown as ShortSugerido;
const OUTRO = { ...SHORT, id: 's2', inicio_seg: 300, fim_seg: 330 } as ShortSugerido;
const video = { currentTime: 0, paused: true };
const videoRef = { current: video } as unknown as RefObject<HTMLVideoElement | null>;
let focar: (short: ShortSugerido) => void;

function Tela() {
  const [foco, setFoco] = useState(SHORT);
  focar = setFoco;
  return (
    <ReguaDeOnda
      corteId="c1"
      duracaoSeg={DURACAO}
      picos={[0, 1]}
      shorts={[SHORT, OUTRO]}
      emFoco={foco}
      video={videoRef}
      tempoAtual={0}
      onSeek={() => undefined}
      onBordas={() => undefined}
      onSegmentos={() => undefined}
      onSelecionar={() => undefined}
    />
  );
}

let agora = 0;
let quadros: (() => void)[] = [];
/** Passa o tempo de tela; tocando, o vídeo anda junto, na velocidade pedida. */
function quadro(ms = 16, velocidade = 1) {
  agora += ms;
  if (!video.paused) video.currentTime += (ms / 1000) * velocidade;
  const daVez = quadros;
  quadros = [];
  daVez.forEach((passo) => passo());
}

let limpar: () => Promise<void>;
let corpo: No;
beforeEach(async () => {
  h.ondas.length = 0;
  quadros = [];
  Object.assign(video, { currentTime: 0, paused: true });
  vi.stubGlobal('requestAnimationFrame', (passo: () => void) => quadros.push(passo));
  vi.stubGlobal('cancelAnimationFrame', () => undefined);
  vi.stubGlobal('getComputedStyle', () => ({ getPropertyValue: () => '' }));
  vi.spyOn(performance, 'now').mockImplementation(() => agora);
  const tela = montarComFoco(<Tela />);
  limpar = tela.limpar;
  corpo = tela.documento.body;
  await assentar();
  quadro();
});
afterEach(async () => {
  await limpar();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('a agulha da régua segue o vídeo', () => {
  it('a cada quadro, sem esperar o aviso do player', () => {
    video.paused = false;
    for (let i = 0; i < 5; i++) {
      quadro(16, 2.5);
      expect(agulhaSeg()).toBeCloseTo(video.currentTime, 6);
    }
    expect(parte<{ style: { width: string } }>('.progress').style.width).toBe(parte<{ style: { left: string } }>('.cursor').style.left);
  });

  it('a onda por tocar começa onde a tocada termina, na ida e na volta', () => {
    const recorte = () => Number(parte<{ style: CSSStyleDeclaration }>('.canvases').style.getPropertyValue('--waveform-progress'));
    const tocado = () => Number.parseFloat(parte<{ style: { width: string } }>('.progress').style.width) / 100;
    for (const instante of [40, 390, 13]) {
      video.currentTime = instante;
      quadro();
      expect(tocado()).toBeCloseTo(instante / DURACAO, 9);
      expect(recorte()).toBeCloseTo(instante / DURACAO, 9);
    }
  });

  it('parado, buscar 3 s adiante com a tela presa por 0,6 s ainda leva a onda até lá', () => {
    video.currentTime = 100;
    quadro();
    video.currentTime = 103;
    quadro(600);
    expect(noMeio()).toBeCloseTo(103, 6);
  });

  it('a 2,5× com a tela presa por 0,4 s, a onda não pula', () => {
    video.currentTime = 40;
    video.paused = false;
    quadro();
    const antes = rolagem().scrollLeft;
    quadro(400, 2.5);
    expect(rolagem().scrollLeft).toBe(antes);
  });

  it('o vídeo que pausa durante um quadro atrasado também não pula', () => {
    video.currentTime = 40;
    video.paused = false;
    quadro();
    const antes = rolagem().scrollLeft;
    video.currentTime += 1;
    video.paused = true;
    quadro(400);
    expect(rolagem().scrollLeft).toBe(antes);
  });

  it('rola quando a agulha chega à beira da vista, e só aí', () => {
    video.currentTime = 40;
    video.paused = false;
    quadro();
    const antes = rolagem().scrollLeft;
    for (let i = 0; i < 100 && rolagem().scrollLeft === antes; i++) quadro(100, 2.5);
    // Meia vista a 49,8 px/s, menos a margem de 16 px.
    expect(video.currentTime - 40).toBeCloseTo((VISTA / 2 - 16) / 49.8, 0);
    expect(noMeio()).toBeCloseTo(video.currentTime, 3);
  });

  it('buscar longe leva a onda até lá, na escala que está na tela', () => {
    video.currentTime = 390;
    quadro();
    expect(noMeio()).toBeCloseTo(390, 6);
  });
});

describe('a mão do operador manda na rolagem', () => {
  it('parado, a onda fica onde ele deixou', () => {
    rolagem().scrollLeft = 12_000;
    quadro();
    quadro();
    expect(rolagem().scrollLeft).toBe(12_000);
  });

  it('tocando, ela não volta sozinha; volta a seguir quando ele busca um ponto', () => {
    video.currentTime = 40;
    video.paused = false;
    quadro();
    quadro();
    rolagem().scrollLeft = 12_000;
    for (let i = 0; i < 50; i++) quadro(16, 2.5);
    expect(rolagem().scrollLeft).toBe(12_000);

    video.currentTime = 100;
    quadro();
    expect(noMeio()).toBeCloseTo(video.currentTime, 3);
  });

  it('tocando, ampliar longe da agulha não leva a vista de volta', async () => {
    video.currentTime = 40;
    video.paused = false;
    quadro();
    quadro();
    rolagem().scrollLeft = 12_000;
    quadro();
    const centro = noMeio();
    clicar(corpo.achar((no) => no.getAttribute('aria-label') === 'Aumentar o zoom da régua')!);
    await assentar();
    for (let i = 0; i < 5; i++) quadro();
    expect(noMeio()).toBeCloseTo(centro, 6);
  });

  it('tocando, ampliar com a agulha perto da beira continua a segui-la', async () => {
    video.currentTime = 40;
    video.paused = false;
    quadro();
    // Sete segundos a 49,8 px/s: a agulha ainda está à vista, e o zoom a empurra para fora.
    for (let i = 0; i < 70; i++) quadro(100);
    expect(video.currentTime).toBeGreaterThan(46);
    clicar(corpo.achar((no) => no.getAttribute('aria-label') === 'Aumentar o zoom da régua')!);
    await assentar();
    for (let i = 0; i < 5; i++) {
      quadro();
      const px = (video.currentTime / DURACAO) * rolagem().scrollWidth - rolagem().scrollLeft;
      expect(px).toBeGreaterThan(0);
      expect(px).toBeLessThan(VISTA);
    }
  });

  it('tocando, trocar de trecho mostra o trecho, e a agulha chegando lá volta a guiar', async () => {
    video.currentTime = 40;
    video.paused = false;
    quadro();
    quadro();
    focar(OUTRO);
    await assentar();
    for (let i = 0; i < 5; i++) quadro();
    expect(noMeio()).toBeCloseTo(300, 6);

    // A agulha entra na vista (~292 s), e é ela quem leva a onda ao sair pelo outro lado.
    video.currentTime = 300;
    quadro();
    const antes = rolagem().scrollLeft;
    for (let i = 0; i < 100 && rolagem().scrollLeft === antes; i++) quadro(100, 2.5);
    expect(noMeio()).toBeCloseTo(video.currentTime, 3);
  });

  it('pausar e tocar de novo também volta a seguir', () => {
    video.currentTime = 40;
    video.paused = false;
    quadro();
    quadro();
    rolagem().scrollLeft = 12_000;
    quadro();
    video.paused = true;
    quadro();
    video.paused = false;
    quadro();
    expect(noMeio()).toBeCloseTo(video.currentTime, 3);
  });
});

describe('onde a régua olha', () => {
  it('abre no começo do trecho em foco, e não onde o vídeo está', () => {
    expect(noMeio()).toBeCloseTo(40, 6);
  });

  it('trocar de trecho leva a vista ao começo dele', async () => {
    focar(OUTRO);
    await assentar();
    expect(noMeio()).toBeCloseTo(300, 6);
  });

  it.each([true, false])('clicar longe do começo de outro trecho mostra o ponto clicado (parado: %s)', async (parado) => {
    video.paused = parado;
    quadro();
    // O clique faz as duas coisas: busca o ponto e põe o trecho em foco.
    video.currentTime = 325;
    quadro();
    focar(OUTRO);
    await assentar();
    for (let i = 0; i < 5; i++) quadro();
    const px = (video.currentTime / DURACAO) * rolagem().scrollWidth - rolagem().scrollLeft;
    expect(Math.abs(px - VISTA / 2)).toBeLessThan(20);
  });

  it('o zoom amplia em volta do que está na vista', async () => {
    rolagem().scrollLeft = 12_000;
    const centro = noMeio();
    const mais = corpo.achar((no) => no.getAttribute('aria-label') === 'Aumentar o zoom da régua')!;
    clicar(mais);
    await assentar();
    expect(rolagem().scrollWidth).toBeCloseTo(LARGURA * 1.5, 3);
    expect(noMeio()).toBeCloseTo(centro, 6);
  });
});
