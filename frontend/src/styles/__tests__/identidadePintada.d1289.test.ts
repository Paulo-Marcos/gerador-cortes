// D-1289: o que o CSS pinta de fato. O `identidade.d1289.test.ts` mede os tokens; este lê as regras que
// escolhem o token: o fundo de cada fita, a palavra acesa do título, a maiúscula e a cor da onda. E mede
// cada voz em TODA superfície, inclusive direto no fundo do app, onde mora a faixa "Fora de sincronia".
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { contraste, sobre, tema, type Rgb } from './pilhaSobreAurora';

const ler = (rel: string) => readFileSync(resolve(__dirname, rel), 'utf-8').replace(/\r\n/g, '\n');
const indexCss = ler('../../index.css').replace(/\/\*[\s\S]*?\*\//g, '');

/** O token que o `index.css` põe no fundo da fita de um tom. */
const fundoDaFita = (tom: string) =>
  new RegExp(`\\.cc-fita\\[data-tom='${tom}'\\]\\s*\\{[^}]*background:\\s*var\\(--cc-([\\w-]+)\\)`).exec(indexCss)?.[1] ?? 'sem-fundo';

const TRES_TEMAS = { 'Ardósia': 'dark', 'Névoa': 'light', 'Cinza 18%': 'cinza' };

describe.each(Object.entries(TRES_TEMAS))('%s', (_nome, atributo) => {
  const t = tema(`:root[data-theme='${atributo}']`);
  const solido = (token: string): Rgb => {
    const [r, g, b, a] = t.cor(token);
    expect(a, `--cc-${token} é opaco`).toBe(1);
    return [r, g, b];
  };

  it('cada voz lê-se em toda superfície, e tingida a 13% onde há fita ou faixa', () => {
    for (const voz of ['ok', 'aviso', 'erro', 'info', 'fire']) {
      for (const fundo of ['bg', 'painel', 'poco', 'vidro-2', 'vidro-3', 'pop'])
        expect(contraste(solido(voz), solido(fundo)), `${voz}/${fundo}`).toBeGreaterThanOrEqual(4.5);
      for (const fundo of ['bg', 'painel', 'poco', 'pop'])
        expect(contraste(solido(voz), sobre([...solido(voz), 0.13], solido(fundo))), `${voz} tingida/${fundo}`).toBeGreaterThanOrEqual(4.5);
    }
  });

  it('as duas fitas cheias leem-se no fundo que o CSS pinta', () => {
    expect(contraste(solido('info'), solido(fundoDaFita('curso')))).toBeGreaterThanOrEqual(4.5);
    expect(contraste(solido('aviso'), solido(fundoDaFita('convite')))).toBeGreaterThanOrEqual(4.5);
  });
});

describe('as regras do index.css', () => {
  it('cada fita cheia tem a cor da sua voz', () => {
    expect([fundoDaFita('curso'), fundoDaFita('convite')]).toEqual(['info-suave', 'feixe-b']);
  });

  it('a palavra acesa do título pesa 700 e não muda de cor', () => {
    expect((/\.text-feixe\s*\{([^}]*)\}/.exec(indexCss)?.[1] ?? '').trim()).toBe('font-weight: 700;');
  });

  it('a maiúscula é só da fita', () => {
    const comMaiuscula = [...indexCss.matchAll(/([^{}]+)\{([^{}]*text-transform:\s*uppercase[^{}]*)\}/g)].map((m) => m[1].trim());
    expect(comMaiuscula).toEqual(['.cc-fita']);
  });
});

it('a onda do editor e a do short saem do token da onda', () => {
  expect(ler('../../features/editor/fase1/TimelinePanel.tsx')).toMatch(/const corDaOnda = root\.getPropertyValue\('--cc-onda'\)/);
  const regua = ler('../../features/shorts/ReguaDeOnda.tsx');
  expect(regua).toMatch(/waveColor: corDaOnda\(/);
  expect(regua).toMatch(/progressColor: corDaOnda\(/);
});
