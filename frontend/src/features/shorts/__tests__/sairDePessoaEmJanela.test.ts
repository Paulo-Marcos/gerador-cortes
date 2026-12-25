import { expect, it } from 'vitest';
import { mudancaDoArranjo } from '../aplicarPalco';

const FULL_HD = { largura: 1920, altura: 1080 };

it.each(['cheia', 'dividida_insert'])('sair de "Pessoa em janela" para %s larga o tamanho dela', (chave) => {
  // Mantido, o tamanho da janela pequena ia junto, e a tela cheia não enchia a tela.
  expect(mudancaDoArranjo(chave, [], {}, FULL_HD, 'pessoa_em_janela')).toEqual({
    arranjo_palco: chave,
    ajustes_palco: {},
  });
});
