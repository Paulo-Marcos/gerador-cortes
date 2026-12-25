import { describe, expect, it } from 'vitest';
import {
  criarParteNoCursor,
  descreverAtraso,
  guardarParte,
  lerRascunho,
  partesDoGesto,
  pedacosDaPrevia,
  problemaDaParte,
  rascunhoDe,
  rascunhoDiz,
  situacaoDaAutomatica,
  type ParteAutomatica,
  type ParteDaSincronia,
} from '../regrasDaParte';

const parte = (inicio_seg: number, fim_seg: number, atraso_ms = 700, alvo: ParteDaSincronia['alvo'] = 'webcam') =>
  ({ inicio_seg, fim_seg, atraso_ms, alvo }) satisfies ParteDaSincronia;
const automatica = (mudancas: Partial<ParteAutomatica> = {}): ParteAutomatica => ({
  camada: 'webcam',
  inicio_seg: 8,
  fim_seg: 20,
  atraso_ms: 600,
  trechos: [{ inicio_seg: 5, fim_seg: 20 }],
  no_bruto: false,
  ...mudancas,
});
const CORTE = { inicio_seg: 0, fim_seg: 100 };

describe('RN-64: marcar uma parte', () => {
  it('nasce no cursor com cinco segundos e o ajuste que já vale ali', () => {
    expect(criarParteNoCursor(CORTE, [], 12.3456, -40)).toEqual(parte(12.346, 17.346, -40));
  });
  it('para na próxima parte e no fim do corte', () => {
    expect(criarParteNoCursor(CORTE, [parte(14, 20)], 12, 0)?.fim_seg).toBe(14);
    expect(criarParteNoCursor(CORTE, [], 98, 0)?.fim_seg).toBe(100);
  });
  it('não nasce em cima de outra nem onde não cabe meio segundo', () => {
    expect(criarParteNoCursor(CORTE, [parte(10, 20)], 12, 0)).toBeNull();
    expect(criarParteNoCursor(CORTE, [], 99.8, 0)).toBeNull();
  });
  it('fora do corte, nasce no começo dele', () => {
    expect(criarParteNoCursor({ inicio_seg: 50, fim_seg: 100 }, [], 3, 0)?.inicio_seg).toBe(50);
  });
  it('recusa cruzamento, parte curta e ajuste acima de dez segundos, como o backend', () => {
    expect(problemaDaParte(parte(10, 20), [parte(19, 30)])).toContain('00:00:19');
    expect(problemaDaParte(parte(10, 10.4), [])).toContain('meio segundo');
    expect(problemaDaParte(parte(10, 20, 10_001), [])).toContain('10 segundos');
    expect(problemaDaParte(parte(10, 20), [parte(20, 30)])).toBeNull();
  });
  it('guarda em ordem e diz onde a parte ficou', () => {
    const [a, b] = [parte(10, 20), parte(30, 40)];
    expect(guardarParte([a, b], parte(50, 60, 100), 0)).toEqual({ partes: [b, parte(50, 60, 100)], indice: 1 });
    expect(guardarParte([b], a)).toEqual({ partes: [a, b], indice: 0 });
  });
});

describe('RN-64: a prévia mostra o que o bruto vai fazer', () => {
  it('duas partes com valores opostos', () => {
    expect(pedacosDaPrevia([parte(10, 20), parte(30, 40, -300, 'tela')], [], 0)).toEqual([
      { inicio_seg: 10, fim_seg: 20, atrasoMs: 700, alvo: 'webcam' },
      { inicio_seg: 30, fim_seg: 40, atrasoMs: -300, alvo: 'tela' },
    ]);
  });
  it('a parte à mão vence a automática no intervalo dela, sem somar', () => {
    expect(pedacosDaPrevia([parte(10, 12, 200)], [automatica()], 0).map((p) => [p.inicio_seg, p.fim_seg, p.atrasoMs])).toEqual([
      [5, 10, 600],
      [10, 12, 200],
      [12, 20, 600],
    ]);
  });
  it('desligar com zero tira a automática só daquele intervalo', () => {
    expect(pedacosDaPrevia([parte(5, 20, 0)], [automatica()], 0)).toEqual([]);
  });
  it('com ajuste do corte inteiro, a imagem anda só o que falta, e a automática não entra', () => {
    expect(pedacosDaPrevia([parte(10, 20, 700)], [automatica()], 200)).toEqual([
      { inicio_seg: 10, fim_seg: 20, atrasoMs: 500, alvo: 'webcam' },
    ]);
    // Zero é "como está na live": a voz andou 200 ms, a imagem toda anda junto.
    expect(pedacosDaPrevia([parte(10, 20, 0)], [], 200)).toEqual([
      { inicio_seg: 10, fim_seg: 20, atrasoMs: -200, alvo: 'imagem' },
    ]);
    expect(pedacosDaPrevia([parte(10, 20, 200)], [], 200)).toEqual([]);
  });
});

describe('RN-64: o que o bruto faz com o que a medida achou', () => {
  const situacao = (a: ParteAutomatica, partes: ParteDaSincronia[] = [], inteiro = 0) =>
    situacaoDaAutomatica(a, partes, inteiro);
  it('corrige agora ou no próximo bruto, e então dá para desligar', () => {
    expect(situacao(automatica({ no_bruto: true }))).toEqual({ texto: 'O bruto já corrige.', gestos: ['mudar', 'desligar'] });
    expect(situacao(automatica()).texto).toBe('O próximo bruto corrige.');
  });
  it('não promete corrigir quando faltaria imagem de antes do começo da live', () => {
    const s = situacao(automatica({ inicio_seg: 0.3, fim_seg: 50, atraso_ms: -733, trechos: [] }));
    expect(s.texto).toBe('O bruto não corrige: não há imagem de antes do começo da live.');
  });
  it('não corrige a tela, nem com ajuste do corte inteiro, nem sem trecho: dá para aceitar', () => {
    for (const s of [situacao(automatica({ camada: 'tela' })), situacao(automatica(), [], 40), situacao(automatica({ trechos: [] }))]) {
      expect(s.texto).toContain('não corrige');
      expect(s.gestos).toEqual(['aceitar', 'mudar']);
    }
  });
  it('com parte à mão em cima do trecho inteiro, quem vale é ela', () => {
    expect(situacao(automatica(), [parte(5, 20)])).toEqual({ texto: 'Vale a parte ajustada à mão.', gestos: [] });
    expect(situacao(automatica(), [parte(20, 30)]).gestos).toContain('desligar');
  });
  it('a parte menor que o trecho deixa a automática no resto, e um gesto a desliga ali', () => {
    const aMao = [parte(12, 18)];
    expect(situacao(automatica(), aMao).gestos).toEqual(['desligar_o_resto']);
    const resto = partesDoGesto('desligar_o_resto', automatica(), aMao);
    expect(resto).toEqual([parte(5, 12, 0), parte(18, 20, 0)]);
    expect(pedacosDaPrevia([...aMao, ...resto], [automatica()], 0)).toEqual([
      { inicio_seg: 12, fim_seg: 18, atrasoMs: 700, alvo: 'webcam' },
    ]);
    // Com ajuste do corte inteiro a automática já não age: não há resto a desligar.
    expect(situacao(automatica(), aMao, 40).gestos).toEqual([]);
  });
  it('vira parte onde a correção age, com o valor medido ou desligada', () => {
    expect(partesDoGesto('mudar', automatica(), [])).toEqual([parte(5, 20, 600)]);
    expect(partesDoGesto('desligar', automatica(), [])).toEqual([parte(5, 20, 0)]);
    expect(partesDoGesto('aceitar', automatica({ trechos: [] }), [])).toEqual([parte(8, 20, 600)]);
  });
  it('diz para que lado a imagem está fora', () => {
    expect(descreverAtraso(700)).toContain('atrasada');
    expect(descreverAtraso(-300)).toContain('300 ms adiantada');
    expect(descreverAtraso(0)).toBe('Sai como está na live.');
  });
});

describe('RN-64: digitar nos campos da parte', () => {
  it('não reescreve o que está sendo digitado, e segue a parte quando ela muda por fora', () => {
    const digitado = { inicio: '00:00:12.5', fim: '00:00:20', ms: '+700' };
    const lida = lerRascunho(digitado, 'webcam') as ParteDaSincronia;
    expect(lida).toEqual(parte(12.5, 20, 700));
    expect(rascunhoDiz(digitado, lida)).toBe(true);
    expect(rascunhoDiz(digitado, parte(12.5, 20, 690))).toBe(false);
    expect(rascunhoDe(lida)).toEqual({ inicio: '00:00:12.500', fim: '00:00:20.000', ms: '700' });
  });
  it('diz o que falta no que não dá para ler', () => {
    expect(lerRascunho({ inicio: '12', fim: '00:00:20', ms: '0' }, 'webcam')).toContain('00:12:30');
    expect(lerRascunho({ inicio: '00:00:12', fim: '00:00:20', ms: '-' }, 'webcam')).toContain('milissegundos');
  });
});
