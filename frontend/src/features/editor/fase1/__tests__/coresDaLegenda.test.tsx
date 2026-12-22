import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { LegendaDaTimeline } from '../LegendaDaTimeline';
import { TOKEN_DA_ONDA, type EstadoDaOnda } from '../ondaPorEstado';

// A legenda mostra cada estado com um pedaço de onda na cor que o canvas pinta, e diz o nome dele.

const html = renderToStaticMarkup(<LegendaDaTimeline corDoCorte="cor-do-corte" />);
const itens = html.split('<li').slice(1);
const texto = (item: string) => item.slice(item.indexOf('>') + 1).split('<').map((parte) => parte.slice(parte.indexOf('>') + 1)).join('');
const doItem = (nome: string) => itens.find((item) => texto(item).includes(nome))!;

const CASOS: [string, EstadoDaOnda, string][] = [
  ['fica, aceso', 'fica', '--cc-onda'],
  ['sai, pela IA', 'ia', '--cc-onda-sai'],
  ['sai, ajustado por você', 'voce', '--cc-onda-voce'],
  ['fora do corte', 'fora', '--cc-onda-fora'],
];

describe('a legenda da onda do Bruto', () => {
  it.each(CASOS)('"%s" traz a onda na cor que o desenho usa', (nome, estado, token) => {
    expect(TOKEN_DA_ONDA[estado]).toBe(token);
    expect(doItem(nome)).toContain(`data-onda="${estado}"`);
    expect(doItem(nome)).toContain(`--onda:var(${token})"`);
    expect(doItem(nome)).toContain('bg-[var(--onda)]');
  });

  it('o fundo de cada caso é o da faixa: o corte, o trecho com tom e véu, e nada fora do corte', () => {
    expect(doItem('fica, aceso')).toContain('--fundo:cor-do-corte');
    for (const nome of ['sai, pela IA', 'sai, ajustado por você']) {
      expect(doItem(nome)).toContain('--fundo:cor-do-corte');
      expect(doItem(nome)).toMatch(/--tom:color-mix\(in oklab, var\(--cc-fg-2\) 42%, transparent\)/);
      expect(doItem(nome)).toContain('--veu:linear-gradient');
      expect(doItem(nome)).toContain('bg-[color:var(--tom)]');
    }
    expect(doItem('fora do corte')).toContain('data-legenda="fora"');
    expect(doItem('fora do corte')).not.toMatch(/--fundo|--tom|--veu/);
  });

  it('o de dentro de outro segue na cor do que o contém, com o contorno na frente da onda', () => {
    const item = doItem('dentro de outro');
    expect(item).toContain('data-onda="ia"');
    expect(item.indexOf('--borda:1px solid var(--cc-onda-sai)')).toBeGreaterThan(item.indexOf('data-onda="ia"'));
  });
});
