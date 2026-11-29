import { describe, expect, it } from 'vitest';
import { DEFINICOES } from './definicoes';

/**
 * D-1186. `ring-foco` só escolhe a cor do anel; sem largura o navegador não
 * pinta nada. A catraca aceitava isso como foco desenhado, e três campos de
 * Configurações ficaram sem foco visível (PR #425).
 */
const contar = (classes: string) =>
  DEFINICOES.semTransicaoTotal.contar(`className="outline-none ${classes}"`, 'src/exemplo.tsx');

describe('D-1186: o foco desenhado exige a largura do anel', () => {
  it.each([
    'focus-visible:ring-foco',
    'focus:ring-iris/40',
    'focus-visible:ring-inset focus-visible:ring-foco',
    'focus-visible:ring-offset-2',
    'focus-visible:ring-[var(--cc-foco)]',
    'focus-visible:ring-[#5b5bd6]',
    'focus-visible:ring-0 focus-visible:ring-foco',
    'focus-visible:ring-[0px]',
  ])('reprova %s', (classes) => {
    expect(contar(classes)).toBe(1);
  });

  it.each([
    'focus-visible:ring-2 focus-visible:ring-foco',
    'focus:ring-1',
    'focus-visible:ring-[3px]',
    'focus-visible:ring-[1.5px]',
    'focus-visible:ring-[0.125rem]',
    'focus-visible:ring-[length:var(--cc-anel)]',
    'focus-visible:ring-[calc(1px+1px)]',
    'focus-visible:outline-2',
    'focus-visible:outline-foco',
  ])('aceita %s', (classes) => {
    expect(contar(classes)).toBe(0);
  });
});
