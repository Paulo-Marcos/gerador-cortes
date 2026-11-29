import { describe, expect, it } from 'vitest';

// D-1217: a barra `CommonTopBar` não era desenhada em tela nenhuma desde a D-728, e levava
// junto um "Mais ações" com canto de caixa. Saiu o componente morto; o arquivo e o caminho
// ficam por causa do `ReadingModal`, que a bancada do editor usa.

describe('o CommonTopBar morto saiu', () => {
  it('o módulo exporta só o ReadingModal: a barra e o menu "Mais ações" não voltam', async () => {
    const modulo: Record<string, unknown> = await import('../CommonTopBar');
    expect(Object.keys(modulo)).toEqual(['ReadingModal']);
    expect(typeof modulo.ReadingModal).toBe('function');
  });
});
