import { expect, it } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import type { LeituraDaCurva } from '../api';
import { GraficoDaCurva } from '../GraficoDaCurva';

// RN-70: o ponto lido pelo teclado ou pelo toque não some quando o ponteiro sai.

const leitura: LeituraDaCurva = {
  pontos: Array.from({ length: 100 }, () => 0.5),
  normal: { pontos: null, base: 0, base_desde: null, faltam: 20 },
  abertura: { segundo: 30, ficaram: 0.5, normal: null },
  quedas: [],
  seguram: [],
};
const noMeio = { clientX: 505, currentTarget: { getBoundingClientRect: () => ({ left: 0, width: 1000 }) } };

async function montar() {
  const tela = montarComElementos(<GraficoDaCurva leitura={leitura} duracaoSeg={1000} />);
  await assentar();
  const cursor = () => tela.achar((n) => n.attributes.role === 'slider')[0];
  return {
    ponto: () => cursor().attributes['aria-valuenow'],
    fazer: (evento: string, extra: object = {}) => tela.disparar(cursor(), evento, extra),
    limpar: tela.limpar,
  };
}

it('com o foco no gráfico, o mouse que sai não apaga o ponto do teclado', async () => {
  const g = await montar();
  await g.fazer('onFocus');
  await g.fazer('onKeyDown', { key: 'End', preventDefault: () => {} });
  await g.fazer('onPointerLeave', { pointerType: 'mouse' });
  expect(g.ponto()).toBe('100');
  await g.limpar();
});

it('no toque, o ponto tocado fica', async () => {
  const g = await montar();
  await g.fazer('onPointerDown', noMeio);
  await g.fazer('onPointerLeave', { pointerType: 'touch' });
  await g.fazer('onFocus');
  expect(g.ponto()).toBe('51');
  await g.limpar();
});

it('o mouse que só passou limpa a leitura ao sair', async () => {
  const g = await montar();
  await g.fazer('onPointerMove', noMeio);
  expect(g.ponto()).toBe('51');
  await g.fazer('onPointerLeave', { pointerType: 'mouse' });
  expect(g.ponto()).toBe('1');
  await g.limpar();
});
