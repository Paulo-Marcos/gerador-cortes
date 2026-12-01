import { afterEach, describe, expect, it } from 'vitest';
import type { PointerEvent as ReactPointerEvent } from 'react';
import { assentar, montar } from '../../__tests__/domMinimo';
import { useArrastoDaOnda } from '../arrastoDaOnda';

// D-1159: o arrasto da onda saiu do `Waveform` (para a filmstrip caber no teto da
// catraca de função) sem mudar o comportamento: arrastar para a esquerda rola para a
// direita, nunca abaixo de zero, e soltar encerra o arrasto.

type Arrasto = ReturnType<typeof useArrastoDaOnda>;

let arrasto: Arrasto;
let limpar: (() => Promise<void>) | null = null;
const rolagens: number[] = [];
const onda = { getScroll: () => 300, setScroll: (px: number) => void rolagens.push(px) };

function Sonda() {
  arrasto = useArrastoDaOnda({ current: onda }, { current: null });
  return null;
}

function ponteiro(clientX: number, button = 0) {
  const alvo = { setPointerCapture: () => undefined, releasePointerCapture: () => undefined };
  return { clientX, button, pointerId: 1, currentTarget: alvo } as unknown as ReactPointerEvent<HTMLDivElement>;
}

afterEach(async () => {
  await limpar?.();
  limpar = null;
  rolagens.length = 0;
});

describe('useArrastoDaOnda', () => {
  it('arrastar desloca a rolagem pelo tanto que o ponteiro andou', async () => {
    limpar = montar(<Sonda />).limpar;
    await assentar();

    arrasto.aoApertar(ponteiro(500));
    await assentar();
    arrasto.aoMover(ponteiro(420));

    expect(arrasto.arrastando).toBe(true);
    expect(rolagens).toEqual([380]);
  });

  it('não rola para antes do começo da onda', async () => {
    limpar = montar(<Sonda />).limpar;
    await assentar();

    arrasto.aoApertar(ponteiro(100));
    arrasto.aoMover(ponteiro(900));

    expect(rolagens).toEqual([0]);
  });

  it('soltar encerra: mover depois não rola mais', async () => {
    limpar = montar(<Sonda />).limpar;
    await assentar();

    arrasto.aoApertar(ponteiro(500));
    arrasto.aoSoltar(ponteiro(500));
    await assentar();
    arrasto.aoMover(ponteiro(100));

    expect(arrasto.arrastando).toBe(false);
    expect(rolagens).toEqual([]);
  });

  it('botão que não é o principal não começa o arrasto', async () => {
    limpar = montar(<Sonda />).limpar;
    await assentar();

    arrasto.aoApertar(ponteiro(500, 2));
    arrasto.aoMover(ponteiro(100));

    expect(rolagens).toEqual([]);
  });
});
