import { describe, expect, it } from 'vitest';
import { limpaSemFire } from '../limpezaDoProjeto';
import { projeto } from './fixtures/projetoDaSala';

// D-1271 (RN-15): a live limpa sai da sala da Biblioteca, menos a que ainda guarda Fire.

describe('limpaSemFire', () => {
  it.each([
    ['limpa, sem Fire', true, 0, true],
    ['limpa, com Fire pendente', true, 1, false],
    ['não limpa, sem Fire', false, 0, false],
    ['não limpa, com Fire', false, 2, false],
  ])('%s', (_, arquivos_limpos, fires_pendentes, esperado) => {
    expect(limpaSemFire(projeto({ arquivos_limpos, fires_pendentes }))).toBe(esperado);
  });
});
