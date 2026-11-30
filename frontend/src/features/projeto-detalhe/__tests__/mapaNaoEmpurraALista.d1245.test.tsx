import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { MapaDaLive, type CorteDoMapa } from '@/components/ui/mapa-da-live';
import { MapaDosCortes } from '../MapaDosCortes';

// D-1245 · Com nenhum corte aberto, o primeiro clique em qualquer controle da lista se
// perdia: o mousedown focava a linha, a linha abria o corte (D-1149), o mapa ganhava o
// resumo e a lista descia 40 px antes do mouseup. O navegador só dá o click quando apertar
// e soltar caem no mesmo lugar. A regra: em Cortes da live o resumo tem lugar marcado, da
// mesma altura cheio ou vazio. O Node não mede pixel: o teste fixa a estrutura que garante
// a altura; a medida no navegador está na demanda.

const CORTES: CorteDoMapa[] = [
  { id: 'a', numero: 1, nome: 'Primeiro', inicioSeg: 300, fimSeg: 900, estado: 'aprovado' },
  { id: 'b', numero: 2, nome: 'Segundo', inicioSeg: 1500, fimSeg: 2200, estado: 'proposto' },
];

const nada = () => {};
const cartao = (abertoId?: string, cortes = CORTES) =>
  renderToStaticMarkup(
    <MapaDosCortes duracaoSeg={7200} cortes={cortes} abertoId={abertoId} onAbrir={nada} prontos={0} fires={0} />,
  );

const LUGAR = /<div data-parte="lugar-do-aberto" class="([^"]*)">/;
const classesDoLugar = (html: string) => html.match(LUGAR)?.[1].split(' ');
const classesDoResumo = (html: string) => html.match(/<p data-parte="aberto" class="([^"]*)">/)![1].split(' ');

describe('D-1245 · abrir um corte não empurra a lista', () => {
  it('sem corte aberto, o mapa já guarda o lugar do resumo, vazio', () => {
    const html = cartao();
    expect(classesDoLugar(html)).toBeDefined();
    expect(html).toMatch(new RegExp(`${LUGAR.source}</div>`));
    expect(html).not.toContain('data-parte="aberto"');
  });

  it('o lugar é o mesmo com e sem corte aberto, e de altura fixa', () => {
    expect(classesDoLugar(cartao('a'))).toEqual(classesDoLugar(cartao()));
    expect(classesDoLugar(cartao())).toEqual(expect.arrayContaining(['mt-3', 'h-7']));
  });

  it('o resumo mora dentro do lugar, ocupa a altura dele e não soma margem', () => {
    const html = cartao('b');
    expect(html).toMatch(new RegExp(`${LUGAR.source}<p data-parte="aberto"`));
    const resumo = classesDoResumo(html);
    expect(resumo).toContain('h-full');
    expect(resumo.filter((c) => /^-?m[tby]?-/.test(c))).toEqual([]);
  });

  it('um corte aberto que saiu da lista (busca) deixa o lugar de pé', () => {
    expect(classesDoLugar(cartao('sumiu'))).toEqual(classesDoLugar(cartao('a')));
  });

  it('live sem corte nenhum não ganha lugar vazio: não há o que abrir', () => {
    expect(cartao(undefined, [])).not.toContain('lugar-do-aberto');
  });

  it('o mapa das outras telas, sem pedir o lugar, segue sem espaço vazio', () => {
    expect(renderToStaticMarkup(<MapaDaLive duracaoSeg={7200} cortes={CORTES} />)).not.toContain('lugar-do-aberto');
    const comAberto = renderToStaticMarkup(<MapaDaLive duracaoSeg={7200} cortes={CORTES} abertoId="a" />);
    expect(comAberto).not.toContain('lugar-do-aberto');
    // A margem é do resumo: quem o esconde (o editor) leva o espaço junto.
    expect(classesDoResumo(comAberto)).toContain('mt-3');
    expect(classesDoResumo(comAberto)).not.toContain('h-full');
  });
});
