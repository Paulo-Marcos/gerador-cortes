import { describe, expect, it } from 'vitest';
import { esperarPrimarios, PRIMARIOS_POR_TELA } from './primariosDaTela';

// D-1177 (auditoria da D-1176): o teste do Ranking usava a chave `Analises` para afirmar zero
// primários. Ranking é outra tela (DIRECAO §7.8, leitura): tem a chave dela na régua.

describe('D-1177 · Ranking na régua de primários', () => {
  it('tem chave própria, de leitura: zero primários', () => {
    expect(PRIMARIOS_POR_TELA).toHaveProperty('Ranking', 0);
  });

  it('a chave reprova o Ranking que ganhar um primário', () => {
    expect(() => esperarPrimarios('<button data-variant="primario">Baixar</button>', 'Ranking')).toThrow();
    expect(() => esperarPrimarios('<button data-variant="secundario">Baixar</button>', 'Ranking')).not.toThrow();
  });
});
