// D-1233 (achado da auditoria do PR #474): a D-1206 passou a coluna de contexto de `vidro` a
// `painel`, porque em Metadados a aurora da capa fica atrás dela, mas a `ColunaRecolhida`
// ficou em `vidro`. Recolher a coluna trocava o painel por uma tira de outro tom, e o botão que
// a devolve ficava quase sobre a aurora nua: com capa branca no Escuro, o ícone `fg-2` sobre
// `vidro` dava 1,3:1.
//
// O ícone é componente de interface, não texto: o piso é 3:1 (WCAG 1.4.11). As cores saem do
// `tokens.css` pelo modelo da D-1233, e o fundo, do HTML que os componentes desenham.
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { ColunaRecolhida, ContextColumn } from '@/upgrade/ContextColumn';
import { descrever, lerBase, pior, TEMAS, textosDo } from './pilhaSobreAurora';

const recolhida = renderToStaticMarkup(
  <div className="ap">
    <ColunaRecolhida titulo="Cortes aprovados" onAbrir={() => {}} />
  </div>,
);
const aberta = renderToStaticMarkup(
  <div className="ap">
    <ContextColumn lista={{ titulo: 'Cortes aprovados', itens: [] }} onRecolher={() => {}} />
  </div>,
);

/** Os fundos que o `<aside>` declara. */
function fundosDoAside(html: string): string[] {
  const classes = /<aside class="([^"]*)"/.exec(html)?.[1].split(/\s+/) ?? [];
  return classes.filter((c) => lerBase(c).tipo === 'fundo');
}

describe('D-1233 · a coluna recolhida', () => {
  it('tem o mesmo fundo da coluna aberta: recolher não muda o tom', () => {
    expect(fundosDoAside(aberta)).toEqual(['bg-painel']);
    expect(fundosDoAside(recolhida)).toEqual(fundosDoAside(aberta));
  });

  // O ícone (lucide) pinta com `currentColor`: no lugar do `<svg>`, um texto herda a mesma cor.
  const icone = textosDo(recolhida.replace(/<svg[\s\S]*?<\/svg>/, 'ícone')).find((t) => t.texto === 'ícone')!;

  it('o teste acha o ícone dentro do botão da tira', () => {
    expect(icone.elementos.map((e) => e.tag)).toEqual(['div', 'aside', 'button']);
  });

  it.each(Object.entries(TEMAS))('o ícone que devolve a coluna passa 3:1 com qualquer capa no tema %s', (_nome, t) => {
    expect(pior(t, icone), descrever(icone)).toBeGreaterThanOrEqual(3);
  });
});
