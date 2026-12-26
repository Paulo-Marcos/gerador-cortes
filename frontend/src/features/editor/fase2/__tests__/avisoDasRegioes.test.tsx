import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { AvisoDasRegioes } from '../AvisoDasRegioes';

const texto = (sumiram: number, encolheram: number, sem_registro = false) =>
  renderToStaticMarkup(<AvisoDasRegioes aviso={{ sumiram, encolheram, sem_registro }} />).replace(/<[^>]+>/g, '');

describe('RN-72 · o que a troca do bruto fez com as regiões', () => {
  it('sem nada a dizer, não ocupa espaço', () => {
    expect(renderToStaticMarkup(<AvisoDasRegioes aviso={null} />)).toBe('');
  });

  it('conta as que saíram e as que encolheram, e diz que voltam', () => {
    expect(texto(1, 0)).toContain('1 região de layout saiu do vídeo');
    expect(texto(2, 1)).toContain('2 regiões de layout saíram do vídeo e 1 região de layout encolheu');
    expect(texto(1, 0)).toContain('Se o trecho voltar, o layout volta com ele.');
  });

  it('bruto antigo sem registro pede para conferir', () => {
    expect(texto(0, 0, true)).toContain('Confira as regiões de layout.');
  });
});
