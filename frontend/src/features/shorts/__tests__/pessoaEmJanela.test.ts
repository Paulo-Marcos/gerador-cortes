import { describe, expect, it } from 'vitest';
import { mudancaDoArranjo } from '../aplicarPalco';

// "Pessoa em janela" usa uma região só. O modal passa tudo o que o trecho não
// marcou, e marcar a tela de carona criaria uma região que ninguém pediu.

const FULL_HD = { largura: 1920, altura: 1080 };

describe('escolher "Pessoa em janela"', () => {
  it('com a pessoa marcada, só troca o arranjo', () => {
    expect(mudancaDoArranjo('pessoa_em_janela', [], {}, FULL_HD, 'pessoa_em_janela')).toEqual({
      arranjo_palco: 'pessoa_em_janela',
    });
  });

  it('vindo de outro arranjo, larga o tamanho ajustado para ele', () => {
    // Sem isto a janela retrato que o trecho já tinha ficava igual, e o clique
    // parecia não fazer nada.
    expect(mudancaDoArranjo('pessoa_em_janela', [], {}, FULL_HD, 'cheia')).toEqual({
      arranjo_palco: 'pessoa_em_janela',
      ajustes_palco: {},
    });
  });

  it('os outros arranjos continuam guardando o ajuste', () => {
    expect(mudancaDoArranjo('cheia', [], {}, FULL_HD, 'dividida_insert')).toEqual({
      arranjo_palco: 'cheia',
    });
  });

  it('sem região nenhuma, marca a pessoa e não a tela', () => {
    const corpo = mudancaDoArranjo('pessoa_em_janela', ['pessoa', 'tela'], {}, FULL_HD);

    expect(corpo.arranjo_palco).toBe('pessoa_em_janela');
    expect(Object.keys(corpo.recortes_palco ?? {})).toEqual(['pessoa']);
  });

  it('a dividida continua marcando as duas', () => {
    const corpo = mudancaDoArranjo('dividida_empilhada', ['pessoa', 'tela'], {}, FULL_HD);

    expect(Object.keys(corpo.recortes_palco ?? {})).toEqual(['pessoa', 'tela']);
  });
});
