import { describe, expect, it } from 'vitest';
import { tempoDaCenaVizinha } from '../navegarPorCena';

// Issue 563: a folga de 1 s do "cena anterior" conta do começo da cena atual. Contada para trás
// a partir da agulha, ela engolia a cena de trás quando essa durava menos de 1 s.

const QUADRO = 1 / 30;
const volta = (inicios: number[], agora: number) =>
  tempoDaCenaVizinha(inicios.map((inicio) => ({ inicio })), agora, 60, 'anterior');

describe('voltar cena a cena', () => {
  it('cena de menos de 1 s não é pulada', () => {
    const inicios = [35, 50, 50.5];
    expect(volta(inicios, 50.5 + QUADRO)).toBeCloseTo(50 + QUADRO);
    expect(volta(inicios, 50 + QUADRO)).toBeCloseTo(35 + QUADRO);
  });

  it('duas cenas que começam no mesmo quadro não prendem a agulha', () => {
    expect(volta([35, 50, 50.01], 50 + QUADRO)).toBeCloseTo(35 + QUADRO);
  });
});
