import { createElement } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { CenaRemotion } from '@/types/models';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { tempoDaCenaVizinha, useNavegarPorCena } from '../navegarPorCena';
import { criarRelogioDoPlayer } from '../relogioDoPlayer';

// Issue 563: avaliar cena a cena. Shift+← e Shift+→ levam a agulha à cena de trás e à da frente.

const cena = (inicio: number, fim: number) => ({ tipo: 'tela_cheia', inicio, fim }) as CenaRemotion;
// Fora de ordem de propósito, e com duas cenas coladas (10–16 e 16–20).
const CENAS = [cena(16, 20), cena(0, 6), cena(10, 16), cena(35, 45)];
const DURACAO = 60;
const QUADRO = 1 / 30;
const proxima = (t: number) => tempoDaCenaVizinha(CENAS, t, DURACAO, 'proxima');
const anterior = (t: number) => tempoDaCenaVizinha(CENAS, t, DURACAO, 'anterior');

describe('para onde a agulha vai', () => {
  it('no começo do corte, a próxima é a segunda cena, e não a que já está na tela', () => {
    expect(proxima(0)).toBeCloseTo(10 + QUADRO);
  });

  it('do vazio entre duas cenas, vai à da frente', () => {
    expect(proxima(25)).toBeCloseTo(35 + QUADRO);
  });

  it('cai dentro da cena: no instante da emenda ainda valeria a cena que acaba ali', () => {
    const t = proxima(12)!;
    expect(t).toBeGreaterThan(16);
    expect(t).toBeLessThan(16 + 2 * QUADRO);
  });

  it('apertar de novo anda: não fica preso na cena em que caiu', () => {
    const visitadas = [0];
    for (let t = proxima(0); t !== null; t = proxima(t)) visitadas.push(Math.floor(t));
    expect(visitadas).toEqual([0, 10, 16, 35]);
  });

  it('já dentro da cena, a anterior volta ao começo dela; no comecinho, vai à de trás', () => {
    expect(anterior(39)).toBeCloseTo(35 + QUADRO);
    expect(anterior(35.5)).toBeCloseTo(16 + QUADRO);
  });

  it('a anterior também anda até a primeira e para nela', () => {
    expect(anterior(anterior(16.1)!)).toBeCloseTo(QUADRO);
    expect(anterior(0.5)).toBeCloseTo(QUADRO);
    expect(anterior(0)).toBeNull();
  });

  it('sem cena naquela direção, ou só com cena depois do fim do corte, não sai do lugar', () => {
    expect(proxima(50)).toBeNull();
    expect(tempoDaCenaVizinha([], 5, DURACAO, 'proxima')).toBeNull();
    expect(tempoDaCenaVizinha([cena(0, 6), cena(90, 95)], 5, DURACAO, 'proxima')).toBeNull();
  });
});

describe('o teclado', () => {
  let limpar: () => Promise<void> = async () => undefined;
  afterEach(() => limpar());

  it('Shift+→ e Shift+← levam a agulha; a seta sozinha não (ela anda 3 s)', async () => {
    const onSeek = vi.fn();
    const relogio = criarRelogioDoPlayer(12);
    const Sonda = () => {
      useNavegarPorCena(CENAS, relogio, DURACAO, onSeek);
      return null;
    };
    ({ limpar } = montar(createElement(Sonda)));
    const global = globalThis as unknown as Record<string, unknown>;
    const ouvintes: Array<(e: unknown) => void> = [];
    (global.document as Record<string, unknown>).querySelector = () => null;
    global.HTMLElement ??= class {};
    global.addEventListener = (tipo: string, ouvinte: (e: unknown) => void) => tipo === 'keydown' && ouvintes.push(ouvinte);
    await assentar();
    const apertar = (key: string, shiftKey: boolean) =>
      ouvintes.forEach((o) => o({ key, shiftKey, ctrlKey: false, metaKey: false, altKey: false, target: null, preventDefault() {} }));

    apertar('ArrowRight', false);
    expect(onSeek).not.toHaveBeenCalled();
    apertar('ArrowRight', true);
    expect(onSeek.mock.lastCall![0]).toBeCloseTo(16 + QUADRO);
    apertar('ArrowLeft', true);
    expect(onSeek.mock.lastCall![0]).toBeCloseTo(10 + QUADRO);
  });
});
