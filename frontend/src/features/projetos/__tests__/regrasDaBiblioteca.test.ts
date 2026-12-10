import { cabecalhoDaBiblioteca, estadoDaCasa, motivoDoErro, saudacao } from '../regrasDaBiblioteca';
import { projeto } from './fixtures/projetoDaSala';

// D-1148 (H-15; DIRECAO §7.1, §7.12 e §11): as regras da Biblioteca saem da listagem.
// D-1282: a régua, as colunas e o mini-mapa do "Continue" saíram com a sala.

describe('saudação', () => {
  it('usa só o primeiro nome do operador', () => {
    expect(saudacao(21, 'Paulo Marcos')).toBe('Boa noite, Paulo.');
    expect(saudacao(9, 'Paulo')).toBe('Bom dia, Paulo.');
    expect(saudacao(14, 'Paulo')).toBe('Boa tarde, Paulo.');
  });

  it('sem nome sai sem nome (§11)', () => {
    expect(saudacao(21, '')).toBe('Boa noite.');
    expect(saudacao(3, '   ')).toBe('Boa noite.');
  });
});

describe('estado da casa (a segunda linha da saudação)', () => {
  it('conta os cortes que esperam o ok antes de tudo', () => {
    const casa = [projeto({ id: 'a', total_cortes: 4 }), projeto({ id: 'b', total_cortes: 2 }), projeto({ id: 'c', status: 'baixando' })];
    expect(estadoDaCasa(casa)).toBe('6 cortes esperam o seu ok.');
    expect(estadoDaCasa([projeto({ total_cortes: 1 })])).toBe('1 corte espera o seu ok.');
  });

  it('depois as prontas, as a caminho e as que esperam; e o canal novo', () => {
    const pronta = projeto({ total_cortes: 2, total_aprovados: 2, total_video_pronto: 2, total_com_meta: 2 });
    expect(estadoDaCasa([pronta])).toBe('1 live está pronta para publicar.');
    expect(estadoDaCasa([projeto({ status: 'baixando' }), projeto({ id: 'x', status: 'analisando' })])).toBe(
      '2 lives estão a caminho.',
    );
    expect(estadoDaCasa([projeto({ total_cortes: 2, total_aprovados: 1 })])).toBe('1 live espera você.');
    expect(estadoDaCasa([projeto({ total_cortes: 1, total_publicados: 1 })])).toBe('Tudo no ar.');
    expect(estadoDaCasa([])).toBe('A sala está pronta. Falta a primeira live.');
  });

  it('o cabeçalho junta a saudação, a data e o estado da casa', () => {
    const agora = new Date(2026, 10, 20, 21, 30);
    expect(cabecalhoDaBiblioteca(agora, 'Paulo', [projeto({ total_cortes: 6 })])).toEqual({
      titulo: 'Boa noite, Paulo.',
      destaque: 'Paulo',
      sobretitulo: 'sex, 20 de nov',
      sub: '6 cortes esperam o seu ok.',
    });
    expect(cabecalhoDaBiblioteca(agora, '', undefined)).toEqual({
      titulo: 'Boa noite.',
      destaque: null,
      sobretitulo: 'sex, 20 de nov',
      sub: undefined,
    });
  });
});

describe('motivo do erro', () => {
  it('a falha de rede vira uma frase do operador; o resto passa como veio', () => {
    expect(motivoDoErro(new TypeError('Failed to fetch'))).toBe(
      'O app não conseguiu falar com o backend. Confira se ele está rodando.',
    );
    expect(motivoDoErro(new Error('Canal sem banco'))).toBe('Canal sem banco');
    expect(motivoDoErro(null)).toBe('A lista de lives não chegou.');
  });
});
