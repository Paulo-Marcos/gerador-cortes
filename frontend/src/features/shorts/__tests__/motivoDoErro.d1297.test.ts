import { describe, expect, it } from 'vitest';
import { SEM_BACKEND, quedaDeRede } from '@/shared/qualidade/__tests__/estadoDeErroNaTela';
import { ErroDaApi } from '@/shared/api/problem';
import { motivoDoErro } from '../shortsApi';

describe('D-1297 · o motivo do erro nos shorts', () => {
  it('a falha de rede vira a frase do app', () => {
    expect(motivoDoErro(quedaDeRede(), 'falhou')).toBe(SEM_BACKEND);
  });

  it('a resposta sem frase não mostra o texto em inglês', () => {
    expect(motivoDoErro(new ErroDaApi(500, '', 'Internal Server Error'), 'falhou')).toBe(
      'O backend respondeu com erro (500).',
    );
  });
});
