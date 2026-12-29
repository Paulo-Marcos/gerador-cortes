import { describe, expect, it, vi } from 'vitest';
import { cruzarComACaixa, desenharColagem } from '../colagemNaPrevia';
import {
  avisosDaSincronia,
  dizerAntesDeLevar,
  dizerLevados,
  dizerSincronia,
  pedacosDoShort,
  somarPasso,
  type SincroniaDoShort,
} from '../sincroniaDoShort';

const CAIXA = { x: 0, y: 0.5, w: 0.25, h: 0.5 };
const sincronia = (mais: Partial<SincroniaDoShort> = {}): SincroniaDoShort => ({
  modo: 'automatico',
  atraso_ms: null,
  alvo: 'webcam',
  maximo_ms: 1500,
  automatico: { situacao: 'no_tempo', atraso_ms: 0, pedacos: [] },
  caixa_da_webcam: CAIXA,
  outros: { mudam: 0, renderizados: 0 },
  bruto_mudou: false,
  video: null,
  video_desatualizado: false,
  ...mais,
});
const CORRIGE = {
  situacao: 'corrige' as const,
  atraso_ms: 733,
  pedacos: [{ inicio_seg: 5, fim_seg: 25, atraso_ms: 733 }],
};
const manual = (atraso_ms: number, alvo: 'webcam' | 'imagem' = 'webcam') =>
  sincronia({ modo: atraso_ms ? 'manual' : 'como_esta', atraso_ms, alvo });
const video = (mais: object) =>
  ({ modo: 'automatico', alvo: 'webcam', situacao: 'corrige', atraso_ms: 733, conferencia: null, ...mais }) as SincroniaDoShort['video'];

describe('RN-88: o que a faixa diz', () => {
  it.each([
    [sincronia({ automatico: CORRIGE }), 'Automático: a boca aparece cerca de 0,7 s depois da voz. O short corrige.'],
    [sincronia({ automatico: { ...CORRIGE, atraso_ms: -400 } }), 'Automático: a boca aparece cerca de 0,4 s antes da voz. O short corrige.'],
    [manual(200), 'À mão: corrige a boca que aparece 200 ms depois da voz (soma ao que o bruto já fez).'],
    [manual(-120), 'À mão: corrige a boca que aparece 120 ms antes da voz (soma ao que o bruto já fez).'],
    [manual(0), 'Por escolha sua, o short sai como o bruto.'],
  ])('diz o lado e o tamanho', (s, frase) => expect(dizerSincronia(s)).toBe(frase));

  it.each([
    ['ja_no_bruto', 'Não mexi, porque o bruto já sai corrigido aqui.'],
    ['pouco', 'Não mexi, porque a live parece só cerca de 0,2 s fora,'],
    ['ajustado_no_corte', 'Não mexi, porque você já acertou a sincronia no corte.'],
    ['bruto_sem_registro', 'Não mexi, porque este bruto é antigo'],
    ['sem_bruto', 'O bruto deste corte não está mais no disco. Refaça o bruto'],
    ['sem_live', 'Não mexi, porque a live não foi medida e o vídeo dela não está mais no disco.'],
    ['sem_sinal', 'Não mexi, porque não deu para medir a boca nesta live.'],
    ['sem_medida', 'A live ainda não foi medida. Meço ao renderizar'],
    ['no_tempo', 'Automático: a live está no tempo neste trecho.'],
  ] as const)('cada motivo tem a sua frase: %s', (situacao, frase) => {
    expect(dizerSincronia(sincronia({ automatico: { situacao, atraso_ms: 200, pedacos: [] } }))).toContain(frase);
  });

  it.each([
    [{ mudam: 1, renderizados: 0 }, 'Muda 1 short deste corte.'],
    [{ mudam: 3, renderizados: 1 }, 'Muda 3 shorts deste corte. 1 já renderizado vai pedir novo render.'],
    [{ mudam: 3, renderizados: 2 }, 'Muda 3 shorts deste corte. 2 já renderizados vão pedir novo render.'],
  ])('antes de levar, diz quantos mudam', (outros, frase) => expect(dizerAntesDeLevar(outros)).toBe(frase));

  it('avisa do bruto trocado e do vídeo que ficou para trás', () => {
    const avisos = avisosDaSincronia({ ...manual(200), bruto_mudou: true, video_desatualizado: true, video: video({}) });
    expect(avisos.map((a) => [a.tom, Boolean(a.confere)])).toEqual([['aviso', true], ['aviso', false]]);
  });

  it.each([
    [{ situacao: 'aplicado', sobra_ms: 10 }, 'inerte', 'só assistindo'],
    [{ situacao: 'fora', sobra_ms: -300 }, 'aviso', '300 ms fora do pedido'],
    [{ situacao: 'nao_deu', sobra_ms: 0 }, 'inerte', 'Não deu para conferir'],
  ])('conta a conferência sem prometer a boca: %o', (conferencia, tom, trecho) => {
    const [aviso] = avisosDaSincronia(sincronia({ video: video({ conferencia }) }));
    expect(aviso.tom).toBe(tom);
    expect(aviso.texto).toContain(trecho);
  });

  it('a conferência do vídeo antigo não aparece junto do aviso de renderizar', () => {
    const s = sincronia({ video_desatualizado: true, video: video({ conferencia: { situacao: 'aplicado', sobra_ms: 0 } }) });
    expect(avisosDaSincronia(s)).toHaveLength(1);
  });

  it('diz se a medição falhou no render', () => {
    expect(avisosDaSincronia(sincronia({ video: video({ situacao: 'falhou' }) }))[0].texto).toContain('medição da live falhou');
  });

  it.each([
    [{ mudados: 0, mantidos: 0 }, 'Nenhum outro short mudou.'],
    [{ mudados: 1, mantidos: 1 }, '1 short mudou. 1 já tinha ajuste seu e ficou como estava.'],
    [{ mudados: 3, mantidos: 2 }, '3 shorts mudaram. 2 já tinham ajuste seu e ficaram como estavam.'],
  ])('conta o que levou aos outros', (levados, frase) => expect(dizerLevados(levados)).toBe(frase));
});

describe('RN-88: o ajuste e a prévia', () => {
  it('soma sobre o que está valendo, até o limite', () => {
    expect(somarPasso(sincronia({ automatico: CORRIGE }), 20)).toBe(753);
    expect(somarPasso(sincronia({ automatico: { ...CORRIGE, situacao: 'pouco' } }), 20)).toBe(20);
    expect(somarPasso(manual(200), -100)).toBe(100);
    expect(somarPasso(manual(1450), 100)).toBe(1500);
    expect(somarPasso(manual(-1450), -100)).toBe(-1500);
  });

  const colagem = { inicio_seg: 5, fim_seg: 40, segmentos: [{ inicio_seg: 30, fim_seg: 40 }, { inicio_seg: 5, fim_seg: 10 }] };

  it('no automático mostra só os pedaços que o render corrige', () => {
    expect(pedacosDoShort(sincronia({ automatico: CORRIGE }), colagem)).toEqual([
      { inicio_seg: 5, fim_seg: 25, atrasoMs: 733, alvo: 'webcam' },
    ]);
  });

  it('à mão vale no short inteiro, na ordem do bruto', () => {
    expect(pedacosDoShort(manual(-120, 'imagem'), colagem)).toEqual([
      { inicio_seg: 5, fim_seg: 10, atrasoMs: -120, alvo: 'imagem' },
      { inicio_seg: 30, fim_seg: 40, atrasoMs: -120, alvo: 'imagem' },
    ]);
  });

  it('"como está" vence o automático', () => {
    expect(pedacosDoShort({ ...manual(0), automatico: CORRIGE }, colagem)).toEqual([]);
  });
});

describe('RN-88: a webcam no tempo dentro da janela do palco', () => {
  it('a parte da caixa que a janela mostra cai no mesmo lugar dela', () => {
    const cola = cruzarComACaixa({ x: 100, y: 0, w: 200, h: 100 }, { x: 0, y: 50, w: 400, h: 200 }, { x: 200, y: 50, w: 200, h: 200 });
    expect(cola).toEqual({ origem: { x: 200, y: 50, w: 100, h: 50 }, destino: { x: 200, y: 150, w: 200, h: 100 } });
  });

  it('a janela que só mostra a tela não leva nada', () => {
    expect(cruzarComACaixa({ x: 0, y: 0, w: 50, h: 50 }, { x: 0, y: 0, w: 50, h: 50 }, { x: 50, y: 0, w: 9, h: 9 })).toBeNull();
  });

  it('só desenha o segundo vídeo enquanto ele está valendo', () => {
    const recorte = { origem: { x: 0, y: 500, w: 100, h: 100 }, destino: { x: 0, y: 0, w: 100, h: 100 } };
    const desenhou = (visibility: string) => {
      const drawImage = vi.fn();
      const segundo = { current: { readyState: 4, videoWidth: 1000, videoHeight: 1000, style: { visibility } } };
      desenharColagem({ drawImage } as never, recorte, { segundo: segundo as never, caixa: CAIXA });
      return drawImage.mock.calls.length;
    };
    expect(desenhou('visible')).toBe(1);
    expect(desenhou('hidden')).toBe(0);
  });
});
