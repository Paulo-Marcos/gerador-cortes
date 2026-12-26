import { describe, expect, it } from 'vitest';
import type { AssuntoDaLive } from '../../api/assuntos';
import { assuntoDoMomento, duracaoDoAssunto, quantosAssuntos } from '../leituraDosAssuntos';

const assunto = (titulo: string, inicio_seg: number, fim_seg: number, sem_fala = false): AssuntoDaLive => ({
  id: titulo, titulo, inicio_seg, fim_seg, sem_fala, resumo: '', tema_sugerido: '',
});
const MAPA = [assunto('Sem fala', 0, 200, true), assunto('Conta de luz', 200, 900), assunto('Escola', 900, 1800)];

describe('o assunto do momento', () => {
  it.each([
    [0, 'Sem fala'],
    [199.9, 'Sem fala'],
    [200, 'Conta de luz'],
    [900, 'Escola'],
    [1800, 'Escola'],
    [5000, 'Escola'],
  ])('em %s s é %s', (tempo, titulo) => {
    expect(assuntoDoMomento(MAPA, tempo)?.titulo).toBe(titulo);
  });
});

it('o intervalo sem fala não conta como assunto', () => {
  expect(quantosAssuntos(MAPA)).toBe(2);
});

it.each([
  [45, '45 s'],
  [59.6, '1 min'],
  [720, '12 min'],
  [3599, '1 h 00'],
  [3900, '1 h 05'],
])('%s s se lê "%s"', (segundos, texto) => {
  expect(duracaoDoAssunto({ inicio_seg: 100, fim_seg: 100 + segundos })).toBe(texto);
});
