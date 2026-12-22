import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { LegendaDaTimeline } from '../LegendaDaTimeline';

// A 1024×768 o painel da linha do tempo já está no teto, e uma terceira linha de legenda
// tirava da tela a faixa "O bruto vai ter". O jsdom não mede altura: aqui se cobra quem
// cede o lugar, e a medida em pixels foi feita no navegador.

const RECOLHE = '[@media(max-height:850px)]:sr-only';
const itens = renderToStaticMarkup(<LegendaDaTimeline corDoCorte="cor-do-corte" />).split('<li').slice(1);

it('em janela baixa só a frase de apoio se recolhe, e segue para o leitor de tela', () => {
  const recolhidos = itens.filter((item) => item.includes(RECOLHE));
  expect(recolhidos).toHaveLength(1);
  expect(recolhidos[0]).toContain('o tom por baixo do véu é a cor da categoria');
});

it('os cinco estados da onda ficam sempre à vista', () => {
  const aVista = itens.filter((item) => !item.includes(RECOLHE));
  expect(aVista).toHaveLength(5);
  for (const item of aVista) expect(item).toContain('data-onda=');
});
