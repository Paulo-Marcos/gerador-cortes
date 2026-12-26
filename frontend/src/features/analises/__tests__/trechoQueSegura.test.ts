import { expect, it } from 'vitest';
import { falarDeQuemSegura } from '../curvaDeRetencao';

// RN-70: o trecho longo que segura pode somar mais de 1 ponto, e a frase diz quanto.
it('diz quanto o trecho longo perdeu, e só chama de "quase ninguém" até 1 ponto', () => {
  const trecho = (variacao: number) => falarDeQuemSegura({ inicio_seg: 30, fim_seg: 390, variacao });
  expect(trecho(-0.06)).toBe('só 6 pontos a menos');
  expect(trecho(-0.01)).toBe('quase ninguém saiu');
  expect(trecho(0.05)).toBe('5 pontos a mais');
});
