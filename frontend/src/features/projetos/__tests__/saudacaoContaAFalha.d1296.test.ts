import { describe, expect, it } from 'vitest';
import { casaEsperaVoce, estadoDaCasa } from '../regrasDaBiblioteca';
import { projeto } from './fixtures/projetoDaSala';

// D-1296 · "2 lives estão a caminho" com outras duas em ERRO na mesma tela. A frase que resume a
// casa conta a falha; a que pede uma decisão sua (ok ou publicar) segue primeiro e sozinha.

const erro = (id: string) => projeto({ id, status: 'erro' });
const baixando = (id: string) => projeto({ id, status: 'baixando' });
const emEdicao = (id: string) => projeto({ id, total_cortes: 2, total_aprovados: 1 });

describe('a saudação com live que falhou', () => {
  it('a falha vem antes das que estão a caminho', () => {
    expect(estadoDaCasa([erro('a'), erro('b'), baixando('c'), baixando('d')])).toBe('2 lives falharam, 2 estão a caminho.');
    expect(estadoDaCasa([erro('a'), baixando('c')])).toBe('1 live falhou, 1 está a caminho.');
  });

  it('e antes das que esperam você, sem contar a falha duas vezes', () => {
    expect(estadoDaCasa([erro('a'), emEdicao('b'), emEdicao('c')])).toBe('1 live falhou, 2 esperam você.');
    const fire = projeto({ id: 'f', total_cortes: 1, total_publicados: 1, fires_pendentes: 1 });
    expect(estadoDaCasa([erro('a'), fire])).toBe('1 live falhou, 1 tem Fire pendente.');
  });

  it('só com falha, a frase é a falha', () => {
    expect(estadoDaCasa([erro('a')])).toBe('1 live falhou.');
    const noAr = projeto({ id: 'n', total_cortes: 1, total_publicados: 1 });
    expect(estadoDaCasa([erro('a'), erro('b'), noAr])).toBe('2 lives falharam.');
  });

  it('a decisão que é sua continua na frente', () => {
    expect(estadoDaCasa([erro('a'), projeto({ id: 'b', total_cortes: 4 })])).toBe('4 cortes esperam o seu ok.');
  });

  it('a falha não acende o destaque: ele é só do ok e da publicação (D-1289)', () => {
    expect(casaEsperaVoce([erro('a'), baixando('b')])).toBe(false);
    expect(casaEsperaVoce([erro('a')])).toBe(false);
  });

  it('sem falha, a frase é a de sempre', () => {
    expect(estadoDaCasa([baixando('c'), baixando('d')])).toBe('2 lives estão a caminho.');
    expect(estadoDaCasa([emEdicao('b')])).toBe('1 live espera você.');
  });
});
