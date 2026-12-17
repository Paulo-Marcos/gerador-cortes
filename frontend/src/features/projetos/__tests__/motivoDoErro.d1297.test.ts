import { describe, expect, it } from 'vitest';
import { ErroDaApi } from '@/shared/api/problem';
import { motivoDoErro } from '../regrasDaBiblioteca';

describe('D-1297 · o motivo do erro na Biblioteca', () => {
  it('o backend que responde com erro chega só com a frase dele', () => {
    const erro = new ErroDaApi(500, '{"detail":"banco do canal trancado"}', 'Internal Server Error');
    expect(motivoDoErro(erro)).toBe('banco do canal trancado');
  });

  it('um erro sem mensagem continua com a frase padrão', () => {
    expect(motivoDoErro(new Error(''))).toBe('A lista de lives não chegou.');
  });
});
