import { describe, expect, it } from 'vitest';
import type { Desvio } from '@/types/models';
import { trechoSobAgulha } from '../agulhaDaOnda';

// D-1238 (auditoria do PR #475): o comentário dizia "vale o mais curto, que a onda
// desenha por cima", e não é sempre verdade. A onda põe a faixa "dentro" (z-index 2)
// por cima dos trechos inteiros (z-index 1) seja qual for a duração; o contorno agora
// segue o desenho onde o CSS o decide, e o mais curto só desempata a mesma camada.

const trecho = (inicio: string, fim: string) => ({ inicio_hms: inicio, fim_hms: fim }) as Desvio;

describe('o contorno vai no trecho que a onda desenha por cima', () => {
  // O (ia, 50 s) contém D (dentro, 30 s); P (ia, 25 s) cruza o fim de D sem caber em
  // ninguém. Aos 37 s os três estão sob a agulha: P é o mais curto, mas D é a faixa
  // "dentro", de z-index maior, e é ela que se vê por cima.
  const O = trecho('00:00:00', '00:00:50');
  const D = trecho('00:00:10', '00:00:40');
  const P = trecho('00:00:35', '00:01:00');

  it('a camada de cima vence o mais curto, em qualquer ordem da lista', () => {
    expect(trechoSobAgulha([O, D, P], 37)).toBe(1);
    expect(trechoSobAgulha([P, D, O], 37)).toBe(1);
  });

  it('na mesma camada, o mais curto, em qualquer ordem da lista', () => {
    // Dois inteiros que se cruzam: a ordem dos nós no DOM é que decide quem fica
    // por cima, e ela muda na rolagem; vale o mais curto (B, 15 s).
    const A = trecho('00:00:10', '00:00:30');
    const B = trecho('00:00:25', '00:00:40');
    expect(trechoSobAgulha([A, B], 27)).toBe(1);
    expect(trechoSobAgulha([B, A], 27)).toBe(0);
  });
});
