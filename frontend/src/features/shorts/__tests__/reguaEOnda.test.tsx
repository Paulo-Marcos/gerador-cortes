import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/features/editor/__tests__/domMinimo';
import { clicar, montarComFoco, type No } from '@/features/editor/__tests__/domComFoco';
import type { ShortSugerido } from '../shortsApi';

// O que a régua dos shorts combina com a onda: clicar busca e seleciona, a borda mexida vira o
// tempo do short (ou do segmento, no colado) e a onda antiga sai de cena ao trocar de corte.

type Onda = ReturnType<typeof criarOnda>;
type Ouvintes = Record<string, (...args: never[]) => void>;

const ouvir = (ouvintes: Ouvintes) => (evento: string, ouvinte: (...args: never[]) => void) => {
  ouvintes[evento] = ouvinte;
  return () => undefined;
};

function criarOnda() {
  const ouvintes: Ouvintes = {};
  const onda = {
    cargas: [] as unknown[][],
    zooms: [] as number[],
    destruida: 0,
    on: ouvir(ouvintes),
    emitir: (evento: string, ...args: unknown[]) => ouvintes[evento]?.(...(args as never[])),
    registerPlugin: () => undefined,
    setVolume: () => undefined,
    getDuration: () => 200,
    getWidth: () => 800,
    getScroll: () => 0,
    setScroll: () => undefined,
    setTime: () => undefined,
    zoom: (px: number) => void onda.zooms.push(px),
    load: async (...args: unknown[]) => void onda.cargas.push(args),
    destroy: () => void (onda.destruida += 1),
  };
  return onda;
}

const h = vi.hoisted(() => ({
  ondas: [] as unknown[],
  regioes: [] as { emitir: (evento: string, regiao: object) => void; postas: { id: string; resize: boolean }[] }[],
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
      const ouvintes: Ouvintes = {};
      const plugin = {
        postas: [] as { id: string; resize: boolean }[],
        on: ouvir(ouvintes),
        emitir: (evento: string, regiao: object) => ouvintes[evento]?.(regiao as never),
        getRegions: () => [],
        clearRegions: () => void (plugin.postas = []),
        addRegion: (regiao: { id: string; resize: boolean }) => void plugin.postas.push(regiao),
      };
      h.regioes.push(plugin);
      return plugin;
    },
  },
}));

const { ReguaDeOnda } = await import('../ReguaDeOnda');

const short = (id: string, inicio: number, fim: number, segmentos: number[][] = []) =>
  ({
    id,
    inicio_seg: inicio,
    fim_seg: fim,
    status: 'sugerido',
    segmentos: segmentos.map(([de, ate]) => ({ inicio_seg: de, fim_seg: ate })),
  }) as unknown as ShortSugerido;

const SIMPLES = short('s1', 40, 70);
const COLADO = short('s2', 100, 150, [
  [100, 115],
  [130, 150],
]);

const feito: unknown[][] = [];
let mudar: (props: { corte?: string; foco?: ShortSugerido }) => void;

function Tela() {
  const [corte, setCorte] = useState('c1');
  const [foco, setFoco] = useState(SIMPLES);
  mudar = (props) => {
    if (props.corte) setCorte(props.corte);
    if (props.foco) setFoco(props.foco);
  };
  return (
    <ReguaDeOnda
      corteId={corte}
      duracaoSeg={200}
      picos={[0, 1]}
      shorts={[SIMPLES, COLADO]}
      emFoco={foco}
      tempoAtual={0}
      onSeek={(t) => void feito.push(['buscar', t])}
      onBordas={(...args) => void feito.push(['bordas', ...args])}
      onSegmentos={(...args) => void feito.push(['segmentos', ...args])}
      onSelecionar={(id) => void feito.push(['selecionar', id])}
    />
  );
}

let limpar: (() => Promise<void>) | null = null;
let corpo: No;

beforeEach(async () => {
  for (const lista of [h.ondas, h.regioes, feito]) lista.length = 0;
  vi.stubGlobal('getComputedStyle', () => ({ getPropertyValue: () => '' }));
  const tela = montarComFoco(<Tela />);
  limpar = tela.limpar;
  corpo = tela.documento.body;
  await assentar();
});

afterEach(async () => {
  await limpar?.();
  limpar = null;
  vi.unstubAllGlobals();
});

const botao = (rotulo: string, no: No = corpo): No | undefined =>
  no.getAttribute('aria-label') === rotulo ? no : no.childNodes.map((filho) => botao(rotulo, filho)).find(Boolean);

describe('a régua dos shorts e a onda', () => {
  it('clicar na onda busca, e clicar num bloco seleciona o short', () => {
    ondas[0].emitir('interaction', 108.5);
    h.regioes[0].emitir('region-clicked', { id: 's2__1' });
    expect(feito).toEqual([
      ['buscar', 108.5],
      ['selecionar', 's2'],
    ]);
  });

  it('só o short em foco tem alça', () => {
    expect(h.regioes[0].postas.map((r) => [r.id, r.resize])).toEqual([
      ['s1__0', true],
      ['s2__0', false],
      ['s2__1', false],
    ]);
  });

  it.each([
    ['fim', { start: 40, end: 72.7 }, { inicio: 40, fim: 72.7 }],
    ['inicio', { start: 38, end: 70 }, { inicio: 38, fim: 70 }],
  ])('mexer na borda do %s grava os tempos do short', (borda, regiao, bordas) => {
    h.regioes[0].emitir('region-updated', { id: 's1__0', ...regiao });
    expect(feito).toEqual([['bordas', 's1', bordas, borda]]);
  });

  it('no short colado, a borda mexida é a do segmento, e os outros ficam', async () => {
    mudar({ foco: COLADO });
    await assentar();
    h.regioes[0].emitir('region-updated', { id: 's2__1', start: 131.5, end: 150 });

    const [[acao, id, segmentos, focarEm]] = feito;
    const tempos = (segmentos as { inicio_seg: number; fim_seg: number }[]).map((s) => [s.inicio_seg, s.fim_seg]);
    expect([acao, id, tempos, focarEm]).toEqual([
      'segmentos',
      's2',
      [
        [100, 115],
        [131.5, 150],
      ],
      131.5,
    ]);
  });

  it('mexida em short fora de foco é ignorada', () => {
    h.regioes[0].emitir('region-updated', { id: 's2__0', start: 90, end: 115 });
    expect(feito).toEqual([]);
  });

  it('os blocos nascem presos ao mouse: para eles, a onda não rola', () => {
    const regiao = { wavesurfer: { getScroll: () => 500 }, _onUpdate: () => undefined };
    h.regioes[0].emitir('region-initialized', regiao);
    expect(regiao.wavesurfer.getScroll()).toBe(0);
  });

  it('o zoom amplia a mesma onda, sem recarregar', async () => {
    clicar(botao('Aumentar o zoom da régua')!);
    await assentar();
    expect(ondas).toHaveLength(1);
    expect(ondas[0].cargas).toHaveLength(1);
    expect(ondas[0].zooms.at(-1)).toBeGreaterThan(50);
  });

  it('trocar de corte destrói a onda antiga e carrega a nova; sair destrói a nova', async () => {
    mudar({ corte: 'c2' });
    await assentar();
    expect(ondas.map((o) => o.destruida)).toEqual([1, 0]);
    expect(String(ondas[1].cargas[0][0])).toContain('/cortes/c2/video-bruto');

    await limpar!();
    limpar = null;
    expect(ondas.map((o) => o.destruida)).toEqual([1, 1]);
  });
});
