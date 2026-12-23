import { describe, expect, it } from 'vitest';
import {
  estaEsperando,
  faltaConferir,
  jaConferida,
  lerConferencia,
  placarDaConferencia,
  type ConferenciaDoShort,
} from '../conferenciaDaLegenda';

// RN-58: a frase que o operador lê. "Sem medida" nunca pode soar como "no tempo".

const conferencia = (parcial: Partial<ConferenciaDoShort>): ConferenciaDoShort => ({
  short_id: 's1',
  situacao: 'sincronizada',
  motivo: '',
  desvio_ms: 0,
  padrao: '',
  comeca_em_seg: 0,
  palavras_casadas: 40,
  palavras_da_legenda: 50,
  fonte_da_legenda: 'asr_local',
  renderizar_resolve: false,
  ...parcial,
});
const fora = (parcial: Partial<ConferenciaDoShort> = {}) =>
  conferencia({ situacao: 'fora', desvio_ms: 420, padrao: 'constante', ...parcial });
const semMedida = (motivo: string, parcial: Partial<ConferenciaDoShort> = {}) =>
  conferencia({ situacao: 'sem_medida', motivo, ...parcial });

describe('a legenda fora do tempo', () => {
  it('diz quanto e para que lado', () => {
    expect(lerConferencia(fora()).selo).toBe('legenda adiantada 0,4 s');
    expect(lerConferencia(fora({ desvio_ms: -600 })).selo).toBe('legenda atrasada 0,6 s');
    expect(lerConferencia(fora({ desvio_ms: -600 })).explicacao).toContain('0,6 s depois da voz');
  });

  it('separa o vídeo inteiro, o que cresce e o trecho', () => {
    expect(lerConferencia(fora()).explicacao).toContain('no vídeo inteiro');
    expect(lerConferencia(fora({ padrao: 'cresce', comeca_em_seg: 12.5 })).explicacao).toBe(
      'A legenda sai do tempo a partir de 00:12.5 e chega a 0,4 s antes da voz.',
    );
    expect(lerConferencia(fora({ padrao: 'trecho', comeca_em_seg: 8 })).explicacao).toContain('A partir de 00:08.0, um trecho');
  });

  it('diz se renderizar de novo resolve, e por quê', () => {
    expect(lerConferencia(fora()).oQueFazer).toMatch(/não deve mudar/);
    const doYoutube = fora({ renderizar_resolve: true, fonte_da_legenda: 'auto_legenda' });
    expect(lerConferencia(doYoutube).oQueFazer).toMatch(/deve resolver.*YouTube/);
    const antigo = fora({ renderizar_resolve: true, fonte_da_legenda: '' });
    expect(lerConferencia(antigo).oQueFazer).toMatch(/deve resolver.*antes da correção/);
  });
});

describe('o que não foi medido', () => {
  it.each([
    'sem_legenda',
    'sem_referencia',
    'sem_arquivo',
    'transcricao_desligada',
    'transcricao_nao_instalada',
    'transcricao_falhou',
    'sem_fala',
    'poucas_palavras',
  ])('%s: diz o motivo e nunca o tom de resolvido', (motivo) => {
    const leitura = lerConferencia(semMedida(motivo));
    expect(leitura.tom).toBe('inerte');
    expect(leitura.explicacao).toMatch(/^Não deu para medir: /);
    expect(leitura.explicacao).not.toContain('desconhecido');
  });

  it('com a legenda do YouTube, pede para assistir', () => {
    const leitura = lerConferencia(semMedida('transcricao_desligada', { fonte_da_legenda: 'auto_legenda' }));
    expect(leitura.oQueFazer).toMatch(/YouTube.*Assista antes/);
  });

  it('sem linha ou de um vídeo antigo, não afirma nada sobre o tempo', () => {
    expect(lerConferencia(undefined).selo).toBe('legenda não conferida');
    expect(lerConferencia(conferencia({ situacao: 'desatualizada' })).selo).toBe('conferência antiga');
  });
});

describe('o que falta conferir', () => {
  it('pede quem não tem resultado do vídeo de hoje, e não quem já espera', () => {
    const lista = [
      undefined,
      conferencia({ situacao: 'desatualizada' }),
      conferencia({ situacao: 'nao_conferida' }),
      conferencia({ situacao: 'na_fila' }),
      conferencia({ situacao: 'conferindo' }),
      conferencia({}),
      fora(),
      semMedida('sem_fala'),
    ];
    expect(faltaConferir(lista)).toEqual([0, 1, 2]);
  });

  it('volta a oferecer quem parou por falta da transcrição', () => {
    expect(faltaConferir([semMedida('transcricao_desligada'), semMedida('poucas_palavras')])).toEqual([0]);
  });

  it('esperando e já conferida não se confundem', () => {
    expect(estaEsperando(conferencia({ situacao: 'na_fila' }))).toBe(true);
    expect(jaConferida(conferencia({ situacao: 'na_fila' }))).toBe(false);
    expect(jaConferida(fora())).toBe(true);
  });
});

it('o placar conta o que não foi medido à parte', () => {
  expect(placarDaConferencia([fora(), conferencia({}), semMedida('sem_fala'), undefined])).toBe(
    'Legendas: 1 fora do tempo da voz · 1 no tempo da voz · 1 sem medida',
  );
  expect(placarDaConferencia([undefined])).toMatch(/Compare o tempo da legenda/);
});
