// D-1289 (ADR-0019): a identidade do CutCut em três temas: Ardósia, Névoa e Cinza 18%.
// Três contratos: (1) os três declaram os mesmos tokens; (2) cada cor tem uma voz só; (3) o que se
// lê passa o piso do WCAG AA medido no `tokens.css`, inclusive nas fitas cheias e no Cinza 18%, que
// por ser meio-tom é onde o contraste acaba primeiro.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import config from '../../../tailwind.config';

const ler = (rel: string) => readFileSync(resolve(__dirname, rel), 'utf-8').replace(/\r\n/g, '\n');
const css = ler('../tokens.css');
const indexCss = ler('../../index.css').replace(/\/\*[\s\S]*?\*\//g, '');
const html = ler('../../../index.html');

type Rgba = [number, number, number, number];

function tema(nome: string) {
  const i = css.indexOf(`:root[data-theme='${nome}']`);
  if (i < 0) throw new Error(`tema ausente: ${nome}`);
  const corpo = css.slice(css.indexOf('{', i) + 1, css.indexOf('}', i));
  const tokens = Object.fromEntries([...corpo.matchAll(/--cc-([\w-]+)\s*:\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]));
  const cor = (token: string): Rgba => {
    const valor = tokens[token] ?? '';
    const hex = /^#([0-9a-f]{6})$/i.exec(valor);
    if (hex) {
      const n = parseInt(hex[1], 16);
      return [(n >> 16) & 255, (n >> 8) & 255, n & 255, 1];
    }
    const rgba = /^rgba\(([^)]+)\)$/.exec(valor);
    if (!rgba) throw new Error(`--cc-${token}: "${valor}" não é cor que se meça`);
    return rgba[1].split(',').map(Number) as Rgba;
  };
  return { tokens, cor };
}

const TEMAS = { 'Ardósia': tema('dark'), 'Névoa': tema('light'), 'Cinza 18%': tema('cinza') };
type Tema = ReturnType<typeof tema>;

const sobre = (frente: Rgba, fundo: Rgba, alfa = frente[3]): Rgba =>
  [0, 1, 2].map((k) => frente[k] * alfa + fundo[k] * (1 - alfa)).concat(1) as Rgba;

function contraste(a: Rgba, b: Rgba): number {
  const lum = (c: Rgba) => {
    const [r, g, bl] = c.slice(0, 3).map((v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

describe('as três paletas', () => {
  it('declaram o mesmo conjunto de tokens', () => {
    const [primeiro, ...resto] = Object.values(TEMAS).map((t) => Object.keys(t.tokens).sort());
    for (const nomes of resto) expect(nomes).toEqual(primeiro);
  });

  it('cada uma diz ao navegador se é clara ou escura', () => {
    const esquemas = [...css.matchAll(/data-theme='(\w+)'\]\s*\{\s*color-scheme:\s*(\w+)/g)].map((m) => [m[1], m[2]]);
    expect(esquemas).toEqual([
      ['dark', 'dark'],
      ['light', 'light'],
      ['cinza', 'light'],
    ]);
  });

  it('o fundo desce de luz na ordem Névoa, Cinza 18%, Ardósia', () => {
    const preto: Rgba = [0, 0, 0, 1];
    const luz = (t: Tema) => contraste(t.cor('bg'), preto);
    expect(luz(TEMAS['Névoa'])).toBeGreaterThan(luz(TEMAS['Cinza 18%']));
    expect(luz(TEMAS['Cinza 18%'])).toBeGreaterThan(luz(TEMAS['Ardósia']));
  });
});

describe.each(Object.entries(TEMAS))('%s', (_nome, t) => {
  const painel = t.cor('painel');
  const fundos = { bg: t.cor('bg'), painel, poco: t.cor('poco'), 'vidro-2': t.cor('vidro-2'), 'vidro-3': t.cor('vidro-3'), pop: t.cor('pop') };

  it('o texto lê-se em toda superfície', () => {
    for (const texto of ['fg', 'fg-2', 'fg-3', 'iris'])
      for (const [nome, fundo] of Object.entries(fundos))
        expect(contraste(t.cor(texto), fundo), `${texto}/${nome}`).toBeGreaterThanOrEqual(4.5);
  });

  it('cada voz lê-se no painel e na fita tingida a 13%', () => {
    for (const voz of ['ok', 'aviso', 'erro', 'info'])
      for (const fundo of [painel, sobre(t.cor(voz), painel, 0.13)])
        expect(contraste(t.cor(voz), fundo), voz).toBeGreaterThanOrEqual(4.5);
  });

  it('as duas fitas cheias e o botão do destaque leem-se', () => {
    expect(contraste(t.cor('info'), t.cor('info-suave')), 'fita do trabalho do app').toBeGreaterThanOrEqual(4.5);
    expect(contraste(t.cor('aviso'), t.cor('feixe-b')), 'fita do que espera').toBeGreaterThanOrEqual(4.5);
    expect(contraste(t.cor('sobre-feixe'), t.cor('feixe-b')), 'botão').toBeGreaterThanOrEqual(4.5);
  });

  it('a agulha e o rótulo dela leem-se, e a onda se distingue do fundo', () => {
    expect(contraste(t.cor('bg'), t.cor('foco')), 'rótulo da agulha').toBeGreaterThanOrEqual(4.5);
    for (const fundo of ['painel', 'poco']) expect(contraste(t.cor('onda'), t.cor(fundo)), `onda/${fundo}`).toBeGreaterThanOrEqual(3);
  });

  it('a borda de campo se vê', () => {
    for (const fundo of [painel, t.cor('bg'), t.cor('poco')])
      expect(contraste(t.cor('fio-campo'), fundo)).toBeGreaterThanOrEqual(3);
  });

  it('cada cor tem uma voz: o destaque não é o neutro, nem o trabalho do app, nem um estado', () => {
    const vozes = ['aviso', 'iris', 'info', 'ok', 'erro'].map((v) => t.tokens[v]);
    expect(new Set(vozes).size).toBe(vozes.length);
    expect(t.tokens['sobre-feixe'], 'o botão e a fita falam a mesma cor').toBe(t.tokens.aviso);
  });

  it('o destaque é cor cheia, e nada emite luz', () => {
    expect([t.tokens['feixe-a'], t.tokens['feixe-c']]).toEqual([t.tokens['feixe-b'], t.tokens['feixe-b']]);
    for (const luz of ['halo-iris', 'halo-menta', 'feixe-brilho', 'pontos', 'fio-topo']) expect(t.cor(luz)[3], luz).toBe(0);
    expect(t.tokens['aurora-forca']).toBe('0');
  });
});

describe('a letra e a forma', () => {
  it('a tela fala Barlow e o número, Roboto Mono, carregadas no index.html', () => {
    expect(indexCss).toMatch(/--font-sans:\s*'Barlow'/);
    expect(indexCss).toMatch(/--font-mono:\s*'Roboto Mono'/);
    expect(html).toContain('family=Barlow:');
    expect(html).toContain('family=Roboto+Mono:');
  });

  it('a barra do sistema nasce com o fundo da Ardósia', () => {
    expect(html).toContain(`<meta name="theme-color" content="${TEMAS['Ardósia'].tokens.bg}"`);
  });

  it('nenhum raio do app é pílula: a forma é de etiqueta', () => {
    const raios = Object.values((config.theme?.extend as { borderRadius: Record<string, string> }).borderRadius);
    for (const raio of raios) expect(parseFloat(raio), raio).toBeLessThanOrEqual(12);
  });

  it('só a fita do que espera por você vem torta', () => {
    const regras = [...indexCss.matchAll(/(\.cc-fita[^{]*)\{([^}]*)\}/g)].map((m) => [m[1].trim(), m[2]]);
    expect(regras.filter(([, corpo]) => corpo.includes('rotate(')).map(([seletor]) => seletor)).toEqual([
      ".cc-fita[data-tom='convite']",
    ]);
  });
});
