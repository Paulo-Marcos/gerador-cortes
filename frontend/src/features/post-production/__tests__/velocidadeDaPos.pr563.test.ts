import { createElement } from 'react';
import { afterEach, describe, expect, it } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { mudarVelocidade, useVelocidadeDaPos, type AcaoDaVelocidade, type VelocidadeDaPos } from '../useVelocidadeDaPos';

// Issue 563: Ctrl+U no Pós vai e volta entre 1x e a velocidade de trabalho, como no Bruto (D-575).

const depoisDe = (...acoes: AcaoDaVelocidade[]) =>
  acoes.reduce(mudarVelocidade, { taxa: 1, trabalho: 0.75 }).taxa;

describe('a velocidade da Pós', () => {
  it('alternar volta a 1x e retoma a última velocidade usada, venha de Ajustes ou do Ctrl+K', () => {
    expect(depoisDe({ padrao: 1.5 }, 'alternar')).toBe(1);
    expect(depoisDe({ padrao: 1.5 }, 'alternar', 'alternar')).toBe(1.5);
    expect(depoisDe({ padrao: 1.5 }, 'aumentar', 'alternar', 'alternar')).toBe(1.75);
  });

  it('sem outra velocidade usada ainda, alterna com 0,75x', () => {
    expect(depoisDe('alternar')).toBe(0.75);
  });

  it('diminuir e aumentar andam 0,25 e param em 0,25x e 4x', () => {
    expect(depoisDe('aumentar')).toBe(1.25);
    expect(depoisDe('diminuir')).toBe(0.75);
    expect(depoisDe({ padrao: 0.25 }, 'diminuir')).toBe(0.25);
    expect(depoisDe({ padrao: 4 }, 'aumentar')).toBe(4);
  });
});

describe('o hook', () => {
  let limpar: () => Promise<void> = async () => undefined;
  afterEach(() => limpar());

  it('abre na velocidade de Ajustes, alterna, e não troca as ações a cada mudança', async () => {
    let atual!: VelocidadeDaPos;
    const Sonda = () => {
      atual = useVelocidadeDaPos(1.5);
      return null;
    };
    ({ limpar } = montar(createElement(Sonda)));
    await assentar();
    expect(atual.taxa).toBe(1.5);
    const { alternar } = atual;
    alternar();
    await assentar();
    expect(atual.taxa).toBe(1);
    expect(atual.alternar).toBe(alternar);
    alternar();
    await assentar();
    expect(atual.taxa).toBe(1.5);
  });
});
