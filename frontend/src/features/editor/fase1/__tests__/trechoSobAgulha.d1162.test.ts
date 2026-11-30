import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Desvio } from '@/types/models';
import * as tempo from '../../timeUtils';
import { trechoSobAgulha } from '../agulhaDaOnda';

// D-1162 (menores da auditoria do PR #413): `trechoSobAgulha` roda a cada quadro.
// Com um trecho dentro de outro (D-1091), o contorno vai no de dentro, que é o que
// está por cima na onda; e as janelas se convertem de hms uma vez por lista.

vi.mock('../../timeUtils', async (original) => {
  const real = await original<typeof import('../../timeUtils')>();
  return { ...real, hmsParaSeg: vi.fn(real.hmsParaSeg) };
});

const desvio = (inicio: string, fim: string) => ({ inicio_hms: inicio, fim_hms: fim }) as unknown as Desvio;

describe('trechoSobAgulha com um trecho dentro de outro', () => {
  const LARGO = desvio('00:00:10', '00:00:40');
  const DE_DENTRO = desvio('00:00:20', '00:00:25');

  it('acende o de dentro, venha ele depois ou antes do que o contém', () => {
    expect(trechoSobAgulha([LARGO, DE_DENTRO], 22)).toBe(1);
    expect(trechoSobAgulha([DE_DENTRO, LARGO], 22)).toBe(0);
  });

  it('fora do de dentro, volta ao de fora', () => {
    expect(trechoSobAgulha([LARGO, DE_DENTRO], 15)).toBe(0);
    expect(trechoSobAgulha([LARGO, DE_DENTRO], 30)).toBe(0);
  });

  it('em três níveis, o mais interno', () => {
    expect(trechoSobAgulha([LARGO, desvio('00:00:15', '00:00:30'), DE_DENTRO], 22)).toBe(2);
  });

  it('dois trechos iguais: o segundo, que a onda desenha como o de dentro', () => {
    expect(trechoSobAgulha([LARGO, desvio('00:00:10', '00:00:40')], 22)).toBe(1);
  });
});

describe('trechoSobAgulha a cada quadro', () => {
  beforeEach(() => vi.mocked(tempo.hmsParaSeg).mockClear());

  it('converte as janelas uma vez por lista, e de novo quando a lista muda', () => {
    const lista = [desvio('00:00:10', '00:00:20'), desvio('00:00:40', '00:00:45')];
    for (let quadro = 0; quadro < 60; quadro += 1) trechoSobAgulha(lista, 12 + quadro / 60);
    expect(tempo.hmsParaSeg).toHaveBeenCalledTimes(4);

    const editada = [desvio('00:00:10', '00:00:22'), lista[1]];
    expect(trechoSobAgulha(editada, 21)).toBe(0);
    expect(tempo.hmsParaSeg).toHaveBeenCalledTimes(8);
  });
});
