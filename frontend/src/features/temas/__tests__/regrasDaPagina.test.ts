import { describe, expect, it } from 'vitest';
import type { PassagemComOrigem } from '@/features/editor/api/temas';
import { filtrarPassagens, linkNoPontoDaLive, ordenarPassagens, resumoDaPagina, temasDasPassagens } from '../regrasDaPagina';

// RN-61: filtro, ordem e link da página dos temas.

const passagem = (id: string, campos: Partial<PassagemComOrigem> = {}): PassagemComOrigem => ({
  id, tema: 'Platão', tema_id: 't1', inicio_seg: 10, fim_seg: 20, fala: '', anotacao: '',
  url_da_live: 'https://www.youtube.com/watch?v=abcdefghijk', data_da_live: '20261020', ...campos,
});
const ids = (ps: PassagemComOrigem[]) => ps.map((p) => p.id);

describe('temasDasPassagens', () => {
  it('conta por tema, em ordem alfabética com acento', () => {
    const ps = [passagem('a'), passagem('b', { tema: 'Ética', tema_id: 't2' }), passagem('c')];
    expect(temasDasPassagens(ps)).toEqual([
      { id: 't2', nome: 'Ética', quantas: 1 },
      { id: 't1', nome: 'Platão', quantas: 2 },
    ]);
  });
});

describe('filtrarPassagens', () => {
  const ps = [
    passagem('fala', { fala: 'A Caverna do filósofo' }),
    passagem('nota', { anotacao: 'usar a caverna na abertura' }),
    passagem('outro', { fala: 'a caverna', tema_id: 't2' }),
    passagem('nada'),
  ];
  it('procura na fala e na anotação, sem caixa nem acento', () => {
    expect(ids(filtrarPassagens(ps, { temaId: '', busca: 'CAVÉRNA' }))).toEqual(['fala', 'nota', 'outro']);
  });
  it('soma o tema com o texto', () => {
    expect(ids(filtrarPassagens(ps, { temaId: 't1', busca: 'caverna' }))).toEqual(['fala', 'nota']);
  });
  it('sem filtro, mostra tudo', () => {
    expect(filtrarPassagens(ps, { temaId: '', busca: '' })).toHaveLength(4);
  });
});

describe('ordenarPassagens', () => {
  const ps = [
    passagem('sem-data', { data_da_live: '' }),
    passagem('nova-depois', { data_da_live: '20261220', inicio_seg: 90 }),
    passagem('velha', { data_da_live: '20260101' }),
    passagem('nova-antes', { data_da_live: '20261220', inicio_seg: 30 }),
  ];
  it('guardadas por último é a ordem que o backend mandou', () => {
    expect(ids(ordenarPassagens(ps, 'guardadas'))).toEqual(ids(ps));
  });
  it('por live, e dentro dela na ordem em que se falou; sem data, no fim', () => {
    expect(ids(ordenarPassagens(ps, 'live-recente'))).toEqual(['nova-antes', 'nova-depois', 'velha', 'sem-data']);
    expect(ids(ordenarPassagens(ps, 'live-antiga'))).toEqual(['velha', 'nova-antes', 'nova-depois', 'sem-data']);
  });
  it('não mistura duas lives do mesmo dia', () => {
    const outra = 'https://www.youtube.com/watch?v=zzzzzzzzzzz';
    const doDia = [passagem('z1', { url_da_live: outra, inicio_seg: 5 }), passagem('a2', { inicio_seg: 50 }), passagem('a1')];
    expect(ids(ordenarPassagens(doDia, 'live-recente'))).toEqual(['a1', 'a2', 'z1']);
  });
});

it('o link abre a live no segundo em que a passagem começa', () => {
  expect(linkNoPontoDaLive(passagem('a', { inicio_seg: 3723.9 }))).toBe('https://www.youtube.com/watch?v=abcdefghijk&t=3723s');
});

it('o resumo conta passagens e temas, no singular e no plural', () => {
  expect(resumoDaPagina([passagem('a')])).toBe('1 passagem guardada em 1 tema');
  expect(resumoDaPagina([passagem('a'), passagem('b', { tema_id: 't2' })])).toBe('2 passagens guardadas em 2 temas');
});
