import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { fotoDoPalco } from '../fotoDoPalco';
import type { ShortSugerido } from '../shortsApi';

const PESSOA = { x: 0, y: 0, w: 300, h: 400 };
const TELA = { x: 9, y: 9, w: 900, h: 500 };
const PADRAO = {
  arranjo: 'dividida_empilhada', janela_cheia: 'pessoa', fundo: 'linho', legenda_cor: '#111111', legenda_fonte: 'Anton',
  recortes: { pessoa: PESSOA, tela: TELA }, ajustes: { pessoa: TELA },
};
const trecho = (mais: object = {}) =>
  ({
    arranjo_palco: '', janela_cheia: '', recortes_palco: {}, ajustes_palco: {}, fundo_editorial: '',
    legenda_cor: '', legenda_fonte: '', palco_preset: '', ...mais,
  }) as unknown as ShortSugerido;

describe('a foto do palco para guardar num preset', () => {
  it('o trecho que segue o corte sai com tudo que herda', () => {
    expect(fotoDoPalco(trecho(), PADRAO)).toMatchObject(PADRAO);
  });

  it('o que o trecho decidiu vence, campo a campo e região a região', () => {
    const foto = fotoDoPalco(trecho({ legenda_cor: '#222222', recortes_palco: { pessoa: TELA } }), PADRAO);
    expect(foto).toMatchObject({ ...PADRAO, legenda_cor: '#222222', recortes: { pessoa: TELA, tela: TELA } });
  });

  it('sem padrão no corte, só o do trecho', () => {
    expect(fotoDoPalco(trecho({ fundo_editorial: 'linho' }), undefined)).toMatchObject({ arranjo: '', fundo: 'linho', recortes: {} });
  });

  it('quem escolheu o próprio preset de recortes guarda as regiões que a tela mostra', () => {
    const doPlano = { pessoa: TELA };
    const foto = fotoDoPalco(trecho({ palco_preset: 'p9', recortes_palco: { tela: PESSOA } }), PADRAO, doPlano);
    expect(foto.recortes).toEqual({ pessoa: TELA, tela: PESSOA });
  });

  it.each([
    ['pessoa_em_janela', PADRAO.arranjo, {}],
    [PADRAO.arranjo, 'pessoa_em_janela', {}],
    ['cheia', PADRAO.arranjo, PADRAO.ajustes],
    ['pessoa_em_janela', 'pessoa_em_janela', PADRAO.ajustes],
  ])('trecho em "%s" e padrão em "%s": o tamanho das janelas segue a regra do render', (proprio, doPadrao, ajustes) => {
    expect(fotoDoPalco(trecho({ arranjo_palco: proprio }), { ...PADRAO, arranjo: doPadrao }).ajustes).toEqual(ajustes);
  });

  it('a chave do arranjo é a do backend', () => {
    const dominio = readFileSync('../backend/app/domain/short/arranjo_short.py', 'utf8');
    expect(dominio).toContain('PESSOA_EM_JANELA = "pessoa_em_janela"');
  });
});
