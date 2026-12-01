import { describe, expect, it } from 'vitest';
import type { Desvio } from '@/types/models';
import {
  quadrosVisiveis,
  tempoNaFaixa,
  veusVisiveis,
  type PlanoDaFaixa,
  type VistaDaOnda,
} from '../posicoesDaFaixa';

// D-1159 (DIRECAO §7.3): a filmstrip mora no MESMO eixo da onda. A onda do wavesurfer
// rola e dá zoom por conta própria; a faixa lê a vista dela (rolagem, larguras, duração)
// e põe cada quadro e cada véu no pixel em que o tempo dele cai na onda.

// A onda tem 120 s de áudio desenhados em 2.400 px (zoom de 20 px/s) e mostra 600 px.
// O áudio começa no segundo 90 da live (o respiro antes do corte).
const VISTA: VistaDaOnda = { rolagem: 0, larguraVisivel: 600, larguraTotal: 2400, duracao: 120 };
const OFFSET = 90;
// O sprite cobre a mesma janela: 60 quadros, um a cada 2 s, a partir do segundo 90.
const PLANO: PlanoDaFaixa = { offset_sec: 90, passo_seg: 2, quantidade: 60 };
const LARGURA = 80;

const trecho = (inicio: string, fim: string, extra: Partial<Desvio> = {}): Desvio => ({
  inicio_hms: inicio,
  fim_hms: fim,
  motivo: 'silêncio',
  origem: 'ia',
  ...extra,
});

describe('quadrosVisiveis', () => {
  it('cobre a parte visível da onda, lado a lado, sem buraco', () => {
    const quadros = quadrosVisiveis(VISTA, PLANO, OFFSET, LARGURA);

    expect(quadros.map((q) => q.esquerda)).toEqual([0, 80, 160, 240, 320, 400, 480, 560]);
  });

  it('cada quadro mostra o instante do meio dele na onda', () => {
    // O primeiro quadro vai de 0 a 80 px = 0 a 4 s; o meio é 2 s = o quadro 1 do sprite.
    const [primeiro, segundo] = quadrosVisiveis(VISTA, PLANO, OFFSET, LARGURA);

    expect(primeiro.indice).toBe(1);
    expect(segundo.indice).toBe(3);
  });

  it('rola junto com a onda: o quadro anda o mesmo tanto que ela', () => {
    const rolada = quadrosVisiveis({ ...VISTA, rolagem: 1000 }, PLANO, OFFSET, LARGURA);

    // 1.000 px de rolagem: o quadro que começa no pixel 960 da onda aparece em −40.
    expect(rolada[0]).toMatchObject({ esquerda: -40, indice: 25 });
    // A chave segue o lugar na onda, não na tela: o React não remonta ao rolar.
    expect(rolada[0].chave).toBe(12);
  });

  it('o zoom muda o tempo de cada quadro, não o tamanho dele', () => {
    // Zoom de 5 px/s: cada quadro de 80 px cobre 16 s.
    const longe = quadrosVisiveis({ ...VISTA, larguraTotal: 600 }, PLANO, OFFSET, LARGURA);

    expect(longe.map((q) => q.indice)).toEqual([4, 12, 20, 28, 36, 44, 52, 59]);
  });

  it('a faixa casa com a live mesmo quando o sprite começa noutro ponto do áudio', () => {
    // O áudio começa no 90, o sprite no 100: o quadro 0 só aparece a partir dos 10 s.
    const [primeiro] = quadrosVisiveis(VISTA, { ...PLANO, offset_sec: 100 }, OFFSET, LARGURA);

    expect(primeiro.indice).toBe(0);
  });

  it('sem onda medida não desenha nada', () => {
    expect(quadrosVisiveis({ ...VISTA, duracao: 0 }, PLANO, OFFSET, LARGURA)).toEqual([]);
    expect(quadrosVisiveis({ ...VISTA, larguraTotal: 0 }, PLANO, OFFSET, LARGURA)).toEqual([]);
  });
});

describe('veusVisiveis', () => {
  it('põe o véu do trecho no mesmo lugar em que a onda o pinta', () => {
    // 01:40 a 01:50 da live = 10 a 20 s do áudio = 200 a 400 px.
    const [veu] = veusVisiveis(VISTA, [trecho('00:01:40', '00:01:50')], OFFSET);

    expect(veu).toMatchObject({ esquerda: 200, largura: 200, classe: 'ia', indice: 0 });
  });

  it('acompanha a rolagem e some quando o trecho sai da tela', () => {
    const desvios = [trecho('00:01:40', '00:01:50'), trecho('00:03:00', '00:03:10')];

    const veus = veusVisiveis({ ...VISTA, rolagem: 300 }, desvios, OFFSET);

    expect(veus).toHaveLength(1);
    expect(veus[0]).toMatchObject({ esquerda: -100, largura: 200, indice: 0 });
  });

  it('a borda do véu diz de quem é o trecho, como na onda', () => {
    const ajustado = trecho('00:01:40', '00:01:50', { origem: 'manual' });

    expect(veusVisiveis(VISTA, [ajustado], OFFSET)[0].classe).toBe('voce');
  });

  it('trecho com o fim antes do início fica fora, como na onda', () => {
    expect(veusVisiveis(VISTA, [trecho('00:01:50', '00:01:40')], OFFSET)).toEqual([]);
  });

  it('trecho que começa antes do áudio é aparado no começo da onda', () => {
    const [veu] = veusVisiveis(VISTA, [trecho('00:01:20', '00:01:35')], OFFSET);

    expect(veu).toMatchObject({ esquerda: 0, largura: 100 });
  });
});

describe('tempoNaFaixa', () => {
  it('o clique na faixa leva ao mesmo instante da onda logo abaixo', () => {
    // 100 px da tela + 1.000 de rolagem = 1.100 px = 55 s do áudio = 145 s da live.
    expect(tempoNaFaixa({ ...VISTA, rolagem: 1000 }, 100, OFFSET)).toBe(145);
  });
});
