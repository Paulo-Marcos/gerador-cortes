import { describe, expect, it } from 'vitest';
import {
  acharTema,
  avisoDeGuardado,
  intervaloDoCorte,
  motivoDoIntervaloInvalido,
  pedidoDeGuardar,
  rotuloDeGuardar,
  sugerirTemas,
} from '../regrasDaPassagem';

// RN-60: o que a tela decide antes de pedir ao backend.

const TEMAS = [{ nome: 'Platão' }, { nome: 'Ética do cuidado' }];
const INTERVALO = { inicio: '00:10:00.500', fim: '00:12:00.000' };

describe('o intervalo que vai para o tema', () => {
  it('o corte inteiro vai do início ao fim dele na live, com os milésimos', () => {
    expect(intervaloDoCorte({ inicio_seg: 600.5, fim_seg: 720 })).toEqual(INTERVALO);
  });

  it('diz por que o intervalo não serve', () => {
    expect(motivoDoIntervaloInvalido(INTERVALO)).toBeNull();
    expect(motivoDoIntervaloInvalido({ inicio: 'dez', fim: '00:12:00' })).toContain('01:23:45');
    expect(motivoDoIntervaloInvalido({ inicio: '00:12:00', fim: '00:12:00' })).toContain('depois do início');
  });
});

describe('o tema digitado', () => {
  it('acha o que já existe sem olhar caixa, acento e espaço', () => {
    expect(acharTema(TEMAS, '  ETICA  do cuidado ')).toBe(TEMAS[1]);
    expect(acharTema(TEMAS, 'Ética')).toBeUndefined();
  });

  it('sugere os que contêm o digitado; vazio ou já escolhido, todos', () => {
    expect(sugerirTemas(TEMAS, 'plat')).toEqual([TEMAS[0]]);
    expect(sugerirTemas(TEMAS, '')).toEqual(TEMAS);
    expect(sugerirTemas(TEMAS, 'platao')).toEqual(TEMAS);
  });

  it('o botão diz se usa um tema que existe ou se cria outro', () => {
    expect(rotuloDeGuardar(TEMAS, '')).toBe('Guardar para o tema');
    expect(rotuloDeGuardar(TEMAS, 'platao')).toBe('Guardar em “Platão”');
    expect(rotuloDeGuardar(TEMAS, ' Sócrates ')).toBe('Criar “Sócrates” e guardar');
  });
});

describe('o pedido ao backend', () => {
  it('leva o intervalo em segundos da live, com o tema e a anotação aparados', () => {
    expect(pedidoDeGuardar({ intervalo: INTERVALO, tema: ' Platão ', anotacao: ' a caverna ' })).toEqual({
      tema: 'Platão',
      inicio_seg: 600.5,
      fim_seg: 720,
      anotacao: 'a caverna',
    });
  });

  it('não existe sem tema ou com o intervalo inválido', () => {
    expect(pedidoDeGuardar({ intervalo: INTERVALO, tema: '  ', anotacao: '' })).toBeNull();
    expect(pedidoDeGuardar({ intervalo: { inicio: '', fim: '' }, tema: 'Platão', anotacao: '' })).toBeNull();
  });

  it('o aviso conta que o repetido não duplicou e se a anotação mudou', () => {
    const passagem = { tema: 'Platão' };
    expect(avisoDeGuardado({ passagem, ja_guardada: false }, 'x')).toBe('Guardado em “Platão”.');
    expect(avisoDeGuardado({ passagem, ja_guardada: true }, '')).toBe('Este intervalo já estava em “Platão”.');
    expect(avisoDeGuardado({ passagem, ja_guardada: true }, 'x')).toContain('A anotação nova');
  });
});
