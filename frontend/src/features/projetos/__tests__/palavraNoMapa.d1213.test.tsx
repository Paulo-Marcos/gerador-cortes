import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { CartaoContinue } from '../CartaoContinue';
import { cortesDoMapa } from '../regrasDaBiblioteca';
import { corte, projeto } from './fixtures/projetoDaSala';

// D-1213: no mini-mapa do "Continue de onde parou", o corte só aprovado (sem render) é lido
// "aprovado". "pronto" é do corte com render final. A LUZ não muda: aprovado continua aceso.
// A Biblioteca não abre corte no mapa, então lá a palavra mora só no `aria-label`.

const CORTES = [
  corte({ id: 'semBruto', numero: 1, status: 'aprovado' }),
  // O export marca `processado` já ao gerar o bruto: aqui ainda não há render.
  corte({ id: 'soBruto', numero: 2, status: 'processado', is_pos_producao: 0 }),
  corte({ id: 'renderizado', numero: 3, status: 'processado', is_pos_producao: 1 }),
  corte({ id: 'proposto', numero: 4, status: 'proposto' }),
  corte({ id: 'riscado', numero: 5, status: 'rejeitado', is_pos_producao: 1 }),
];

const html = renderToStaticMarkup(
  <CartaoContinue
    projeto={projeto({ id: 'p1', total_cortes: 5 })}
    passo={{ texto: 'Revisar', to: '/projetos/p1' }}
    cortes={cortesDoMapa(CORTES, 'p1')}
    ir={() => undefined}
  />,
);

const pilula = (id: string) => html.match(new RegExp(`<a data-corte="${id}"[^>]*>.*?</a>`))![0];
const rotulo = (id: string) => pilula(id).match(/aria-label="([^"]*)"/)![1];
const classes = (id: string) => pilula(id).match(/<a [^>]*class="([^"]*)"/)![1].split(' ');

describe('D-1213 · a palavra no mapa da Biblioteca', () => {
  it.each([
    ['semBruto', 'aprovado'],
    ['soBruto', 'aprovado'],
    ['renderizado', 'pronto'],
    ['proposto', 'proposto'],
    ['riscado', 'riscado'],
  ])('o rótulo do corte %s termina em "%s"', (id, fim) => {
    expect(rotulo(id).endsWith(`, ${fim}`)).toBe(true);
  });

  it.each(['semBruto', 'soBruto', 'renderizado'])('a luz não muda: %s segue aceso', (id) => {
    expect(classes(id)).toContain('bg-fg/[.88]');
    expect(classes(id)).not.toContain('bg-vidro-3');
    expect(pilula(id)).toMatch(/<span class="text-app [^"]*">/);
  });

  it('proposto segue de vidro e riscado, tracejado', () => {
    expect(classes('proposto')).toContain('bg-vidro-3');
    expect(classes('proposto')).not.toContain('bg-fg/[.88]');
    expect(classes('riscado')).toContain('border-dashed');
  });
});
