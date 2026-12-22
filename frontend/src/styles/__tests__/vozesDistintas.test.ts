// Issue 569: o roxo, o verde e o laranja passavam no contraste com o fundo, mas eram pastéis de mesma
// luz: na Ardósia, "o app trabalha" (info) e "pronto" (ok) ficavam a 0,054 um do outro em OKLab. O que
// distingue um estado do vizinho é a distância entre as vozes, e é ela que se mede aqui, nos três temas.
// Clarear ou acinzentar um token de volta reprova. O contraste com o fundo é do `identidade.d1289.test.ts`.
import { describe, expect, it } from 'vitest';
import { croma, distancia, oklab, VISOES, type Visao } from './distanciaDeCor';
import { contraste, TEMAS, type Rgb } from './pilhaSobreAurora';

const ESTADOS = ['aviso', 'info', 'ok', 'erro'];
const DALTONISMOS = (Object.keys(VISOES) as Visao[]).filter((v) => v !== 'comum');

/** Os pisos por tema. O Cinza 18% tem os menores: no meio-tom, a voz que se lê é quase preta. */
const PISOS = {
  escuro: {
    entreEstados: 0.11, daltonico: 0.045, doNeutro: 0.07, doFire: 0.09, feixe: 0.11, trabalho: 0.07,
    croma: { aviso: 0.115, info: 0.08, ok: 0.115, erro: 0.11, fire: 0.11 },
  },
  claro: {
    entreEstados: 0.15, daltonico: 0.05, doNeutro: 0.11, doFire: 0.09, feixe: 0.18, trabalho: 0.09,
    croma: { aviso: 0.17, info: 0.12, ok: 0.08, erro: 0.135, fire: 0.105 },
  },
  cinza: {
    entreEstados: 0.09, daltonico: 0.03, doNeutro: 0.075, doFire: 0.04, feixe: 0.125, trabalho: 0.075,
    croma: { aviso: 0.063, info: 0.095, ok: 0.06, erro: 0.095, fire: 0.08 },
  },
};

const pares = (vozes: string[]) => vozes.flatMap((a, i) => vozes.slice(i + 1).map((b) => [a, b] as const));

describe.each(Object.entries(PISOS))('%s', (nome, piso) => {
  const t = TEMAS[nome as keyof typeof TEMAS];
  const cor = (token: string) => t.cor(token).slice(0, 3) as Rgb;
  const longe = (a: string, b: string, minimo: number, visao: Visao = 'comum') =>
    expect(distancia(cor(a), cor(b), visao), `${a}/${b} (${visao})`).toBeGreaterThanOrEqual(minimo);

  it('cada cor de estado se distingue das outras três', () => {
    for (const [a, b] of pares(ESTADOS)) longe(a, b, piso.entreEstados);
  });

  it('nenhum par de estados se funde para quem tem daltonismo', () => {
    for (const visao of DALTONISMOS) for (const [a, b] of pares(ESTADOS)) longe(a, b, piso.daltonico, visao);
  });

  it('nenhum estado se confunde com o neutro de marca', () => {
    for (const voz of ESTADOS) longe(voz, 'iris', piso.doNeutro);
  });

  it('o laranja do Fire não é o vermelho, nem o destaque, nem outro estado', () => {
    for (const voz of ESTADOS) longe('fire', voz, piso.doFire);
  });

  it('cada voz tem força: não volta a ser pastel', () => {
    for (const [voz, minimo] of Object.entries(piso.croma)) expect(croma(cor(voz)), voz).toBeGreaterThanOrEqual(minimo);
  });

  it('o fundo do destaque e o do trabalho do app se soltam do painel, e um do outro', () => {
    longe('feixe-b', 'painel', piso.feixe);
    longe('info-suave', 'painel', piso.trabalho);
    longe('feixe-b', 'info-suave', piso.trabalho);
  });

  it('o contorno do destaque se vê a 3:1', () => {
    for (const fundo of ['bg', 'painel', 'poco'])
      expect(contraste(cor('feixe-fio'), cor(fundo)), `feixe-fio/${fundo}`).toBeGreaterThanOrEqual(3);
  });

  it('os tokens gêmeos andam juntos', () => {
    expect(cor('sobre-feixe'), 'o botão e a fita').toEqual(cor('aviso'));
    expect(cor('violeta'), 'a redundância e o trabalho do app').toEqual(cor('info'));
    expect(cor('erro-cheio'), 'o erro e o fundo cheio dele').toEqual(cor('erro'));
  });
});

it('o destaque continua roxo na Ardósia e na Névoa, e dourado no Cinza 18%', () => {
  const matiz = (t: (typeof TEMAS)['escuro'], token: string) => {
    const [, a, b] = oklab(t.cor(token).slice(0, 3) as Rgb);
    return ((Math.atan2(b, a) * 180) / Math.PI + 360) % 360;
  };
  for (const t of [TEMAS.escuro, TEMAS.claro])
    for (const token of ['aviso', 'feixe-b', 'feixe-fio']) {
      expect(matiz(t, token), token).toBeGreaterThan(280);
      expect(matiz(t, token), token).toBeLessThan(310);
    }
  for (const token of ['aviso', 'feixe-b', 'feixe-fio']) {
    expect(matiz(TEMAS.cinza, token), token).toBeGreaterThan(65);
    expect(matiz(TEMAS.cinza, token), token).toBeLessThan(90);
  }
});
