import { describe, expect, it } from 'vitest';
import type { Desvio } from '@/types/models';
import { legendaEm, trechoEm } from '../legendaDoTrecho';

// D-1238 (auditoria do PR #475): com um trecho dentro de outro, o contorno da agulha
// já ia no de dentro (D-1162), mas a legenda sobre o vídeo pegava o primeiro da lista
// e explicava o de fora. A legenda nomeia o trecho do contorno.

const trecho = (inicio: string, fim: string, motivo: string, categoria: string) =>
  ({ inicio_hms: inicio, fim_hms: fim, motivo, categoria }) as Desvio;

const LARGO = trecho('00:00:10', '00:00:40', 'Conversa fora do tema.', 'digressao');
const DE_DENTRO = trecho('00:00:20', '00:00:25', 'Silêncio de cinco segundos.', 'silencio');

describe('a legenda nomeia o trecho do contorno', () => {
  it('no de dentro, o de dentro, venha ele antes ou depois do que o contém', () => {
    expect(trechoEm([LARGO, DE_DENTRO], 22)).toBe(DE_DENTRO);
    expect(trechoEm([DE_DENTRO, LARGO], 22)).toBe(DE_DENTRO);
    expect(legendaEm([LARGO, DE_DENTRO], 22)).toEqual({ texto: 'Silêncio de cinco segundos.', rotulo: 'silencio' });
  });

  it('fora do de dentro, o de fora', () => {
    expect(trechoEm([DE_DENTRO, LARGO], 15)).toBe(LARGO);
  });
});
