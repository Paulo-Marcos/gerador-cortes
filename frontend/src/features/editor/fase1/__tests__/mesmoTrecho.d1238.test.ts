import { describe, expect, it } from 'vitest';
import type { Desvio } from '@/types/models';
import { trechoSobAgulha } from '../agulhaDaOnda';
import { findDesvioAtTime } from '../desvioUtils';
import { trechoEm } from '../legendaDoTrecho';

// D-1238 (auditoria do PR #475): o salto do "sem cortes" pegava o primeiro trecho da
// lista e pulava para o fim dele. Agora ele fala do mesmo trecho que o contorno e a
// legenda, e pula aonde o render volta: o fim do bloco que sai, os sobrepostos e os
// que se encostam fundidos (`mesclar_desvios_sobrepostos`).

const trecho = (inicio: string, fim: string) => ({ inicio_hms: inicio, fim_hms: fim, motivo: '' }) as Desvio;

const LARGO = trecho('00:00:10', '00:00:40');
const DE_DENTRO = trecho('00:00:20', '00:00:25');

describe('o salto vai ao fim do bloco que sai, como o render', () => {
  it('no de dentro listado antes, pula até o fim do de fora, e não para dentro dele', () => {
    expect(findDesvioAtTime([DE_DENTRO, LARGO], 22)?.endSec).toBe(40);
  });

  it('em dois que se cruzam, pula até o fim do segundo', () => {
    const lista = [trecho('00:00:10', '00:00:30'), trecho('00:00:25', '00:00:40')];
    expect(findDesvioAtTime(lista, 15)?.endSec).toBe(40);
  });

  it('em dois que se encostam, pula os dois de uma vez', () => {
    const lista = [trecho('00:00:10', '00:00:20'), trecho('00:00:20', '00:00:30')];
    expect(findDesvioAtTime(lista, 15)?.endSec).toBe(30);
  });

  it('o trecho que ele devolve é o do contorno', () => {
    expect(findDesvioAtTime([LARGO, DE_DENTRO], 22)?.desvio).toBe(DE_DENTRO);
  });
});

describe('contorno, legenda e salto apontam o mesmo trecho', () => {
  it('com uma faixa "dentro" cruzada por um trecho mais curto', () => {
    const lista = [trecho('00:00:00', '00:00:50'), trecho('00:00:10', '00:00:40'), trecho('00:00:35', '00:01:00')];
    const doContorno = lista[trechoSobAgulha(lista, 37)];
    expect(trechoEm(lista, 37)).toBe(doContorno);
    expect(findDesvioAtTime(lista, 37)?.desvio).toBe(doContorno);
  });
});
