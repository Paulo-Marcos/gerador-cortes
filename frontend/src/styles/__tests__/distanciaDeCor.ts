// A distância entre duas cores como o olho a vê (OKLab), também para quem tem daltonismo.
// O contraste WCAG só compara luz: dois pastéis de mesma luz passam no fundo e se confundem entre si.
import type { Rgb } from './pilhaSobreAurora';

type Matriz = [Rgb, Rgb, Rgb];

/** Machado, Oliveira e Fernandes (2009), severidade 1, sobre RGB linear. */
export const VISOES = {
  comum: [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
  protanopia: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
  deuteranopia: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
  tritanopia: [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.3039]],
} satisfies Record<string, Matriz>;
export type Visao = keyof typeof VISOES;

const linear = (canal: number) => {
  const s = canal / 255;
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
};
const vezes = (m: Matriz, [x, y, z]: Rgb) => m.map((l) => l[0] * x + l[1] * y + l[2] * z) as Rgb;

const PARA_LMS: Matriz = [[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]];
const PARA_LAB: Matriz = [[0.2104542553, 0.793617785, -0.0040720468], [1.9779984951, -2.428592205, 0.4505937099], [0.0259040371, 0.7827717662, -0.808675766]];

export function oklab(cor: Rgb, visao: Visao = 'comum'): Rgb {
  const visto = vezes(VISOES[visao], cor.map(linear) as Rgb).map((v) => Math.min(1, Math.max(0, v))) as Rgb;
  return vezes(PARA_LAB, vezes(PARA_LMS, visto).map(Math.cbrt) as Rgb);
}

export function distancia(a: Rgb, b: Rgb, visao: Visao = 'comum'): number {
  const [x, y] = [oklab(a, visao), oklab(b, visao)];
  return Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]);
}

/** A força da cor: zero é cinza. */
export const croma = (cor: Rgb) => Math.hypot(oklab(cor)[1], oklab(cor)[2]);
