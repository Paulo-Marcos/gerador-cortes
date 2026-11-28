import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { MapaDaLive } from '../mapa-da-live';

// D-1214 · O eixo do mapa da live fala UM formato: h:mm:ss com 1 h ou mais, m:ss abaixo
// disso. Antes, "2:30" (2 h 30) convivia com "3:00:00" e encostava nele.

// Medidas no navegador: 7 px por caractere do eixo (mono 12 px); o mini-mapa mais estreito
// tem ~310 px (Biblioteca a 1100) e o grande ~600 px (Cortes da live a 800).
const PX_POR_CARACTERE = 7;
const FOLGA_MINIMA_PX = 8;
const LARGURA = { mini: 310, normal: 600 } as const;
type Tamanho = keyof typeof LARGURA;

type Rotulo = { texto: string; de: number; ate: number };

/** Lê os rótulos do eixo no HTML e calcula a caixa de cada um na largura dada. */
function eixo(duracaoSeg: number, tamanho: Tamanho): Rotulo[] {
  const html = renderToStaticMarkup(
    <MapaDaLive duracaoSeg={duracaoSeg} cortes={[]} tamanho={tamanho} />,
  );
  const tempos = html.slice(html.indexOf('data-parte="tempos"'));
  const largura = LARGURA[tamanho];
  return [...tempos.matchAll(/<span([^>]*)>([\d:]+)<\/span>/g)]
    .map(([, atributos, texto]) => {
      const w = texto.length * PX_POR_CARACTERE;
      const x = /--x:([\d.]+)%/.exec(atributos);
      const de = x
        ? (Number(x[1]) / 100) * largura - w / 2
        : atributos.includes('right-0')
          ? largura - w
          : 0;
      return { texto, de, ate: de + w };
    })
    .sort((a, b) => a.de - b.de);
}

const textos = (r: Rotulo[]) => r.map((x) => x.texto);
const menorFolga = (r: Rotulo[]) => Math.min(...r.slice(1).map((x, i) => x.de - r[i].ate));

const TAMANHOS: Tamanho[] = ['mini', 'normal'];

describe('eixo do mapa da live (D-1214)', () => {
  it.each(TAMANHOS)('live de 3 h (%s): todo o eixo em h:mm:ss', (tamanho) => {
    const lidos = textos(eixo(10800, tamanho));
    expect(lidos[0]).toBe('0:00:00');
    expect(lidos.at(-1)).toBe('3:00:00');
    expect(lidos.length).toBeGreaterThan(2);
    for (const t of lidos) expect(t).toMatch(/^\d+:[0-5]\d:[0-5]\d$/);
  });

  it('live de 3 h: o mini rotula de hora em hora; o grande, de meia em meia', () => {
    expect(textos(eixo(10800, 'mini'))).toEqual(['0:00:00', '1:00:00', '2:00:00', '3:00:00']);
    expect(textos(eixo(10800, 'normal'))).toEqual([
      '0:00:00',
      '0:30:00',
      '1:00:00',
      '1:30:00',
      '2:00:00',
      '2:30:00',
      '3:00:00',
    ]);
  });

  it.each(TAMANHOS)('live de 40 min (%s): todo o eixo em m:ss', (tamanho) => {
    expect(textos(eixo(2400, tamanho))).toEqual(['0:00', '30:00', '40:00']);
  });

  it('a virada é em 1 h: 59:59 é m:ss, 1 h cravada é h:mm:ss', () => {
    expect(textos(eixo(3599, 'normal'))).toEqual(['0:00', '30:00', '59:59']);
    expect(textos(eixo(3600, 'normal'))).toEqual(['0:00:00', '0:30:00', '1:00:00']);
  });

  // De 20 min a 12 h, de minuto em minuto: nenhum rótulo encosta em outro, o do fim incluso.
  // Em faixas porque a varredura inteira num caso só passava dos 5 s com a suíte toda rodando.
  const FAIXAS = [1200, ...[2, 4, 6, 8, 10, 12].map((h) => h * 3600)];
  describe.each(TAMANHOS)('%s: em qualquer duração os rótulos guardam folga', (tamanho) => {
    it.each(FAIXAS.slice(1).map((ate, i) => [FAIXAS[i], ate]))('de %is a %is', (de, ate) => {
      const apertadas: string[] = [];
      for (let dur = de; dur <= ate; dur += 60) {
        const folga = menorFolga(eixo(dur, tamanho));
        if (folga < FOLGA_MINIMA_PX) apertadas.push(`${dur}s: ${Math.round(folga)}px`);
      }
      expect(apertadas).toEqual([]);
    });
  });

  it('live longa no mini: os rótulos caem em hora cheia', () => {
    const meio = textos(eixo(8 * 3600, 'mini')).slice(1, -1);
    expect(meio.length).toBeGreaterThan(0);
    for (const t of meio) expect(t).toMatch(/:00:00$/);
  });

  it('rótulo que sai não leva a linha: as marcas de 30 em 30 min continuam na pista', () => {
    const html = renderToStaticMarkup(
      <MapaDaLive duracaoSeg={10800} cortes={[]} tamanho="mini" />,
    );
    expect(html.match(/data-marca=/g)).toHaveLength(5);
  });
});
