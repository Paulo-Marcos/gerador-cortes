import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { ReferenciaDoPublicoGrade } from '../ReferenciaDoPublicoGrade';
import { gradeDasFaixas } from '../escalonamentoPublico';

/**
 * D-1187. O operador compara a grade com o relatório do Studio pela cor. O
 * `aria-label` de cada célula já tinha teste; o tom, não — o forte podia cair
 * no mesmo azul suave do médio sem nada reprovar.
 */
const DIAS = ['segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo'];

const CORES = {
  forte: ['bg-iris', 'text-sobre-iris'],
  médio: ['bg-iris-suave'],
  fraco: ['bg-poco'],
};
const TODAS = Object.values(CORES).flat();

const html = renderToStaticMarkup(
  <ReferenciaDoPublicoGrade
    grade={gradeDasFaixas([
      { dia: 5, inicio: 12, fim: 13, intensidade: 'forte' },
      { dia: 5, inicio: 14, fim: 15, intensidade: 'fraco' },
    ])}
    diasDaSemana={DIAS}
    onTrocar={() => {}}
  />,
);

/** As classes de cor de um trecho de HTML, comparadas como token inteiro. */
function coresDe(classes: string | undefined): string[] {
  return (classes ?? '').split(' ').filter((c) => TODAS.includes(c));
}

function corDaCelula(rotulo: string): string[] {
  const botao = html.match(new RegExp(`<button[^>]*aria-label="${rotulo}"[^>]*>`))?.[0];
  return coresDe(botao?.match(/class="([^"]*)"/)?.[1]);
}

function corDaLegenda(rotulo: string): string[] {
  const amostra = html.match(new RegExp(`<span class="([^"]*)"></span>${rotulo}</span>`));
  return coresDe(amostra?.[1]);
}

describe('D-1187: as três intensidades da grade do público', () => {
  it.each([
    ['forte', 'sábado 12h: forte', CORES.forte],
    ['médio', 'sábado 13h: médio', CORES.médio],
    ['fraco', 'sábado 14h: fraco', CORES.fraco],
  ])('a célula %s sai com a cor dela', (_nome, rotulo, esperado) => {
    expect(corDaCelula(rotulo).sort()).toEqual([...esperado].sort());
  });

  it.each(Object.entries(CORES))('a legenda de %s repete a cor da célula', (rotulo, esperado) => {
    expect(corDaLegenda(rotulo).sort()).toEqual([...esperado].sort());
  });

  it('forte, médio e fraco não dividem nenhuma classe de cor', () => {
    const vistas = ['sábado 12h: forte', 'sábado 13h: médio', 'sábado 14h: fraco'].flatMap(
      corDaCelula,
    );

    expect(vistas.length).toBeGreaterThanOrEqual(3);
    expect(new Set(vistas).size).toBe(vistas.length);
  });
});
