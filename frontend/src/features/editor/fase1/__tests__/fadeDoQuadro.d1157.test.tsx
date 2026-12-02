import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { PalcoSobreOQuadro } from '../PalcoSobreOQuadro';

// D-1157 (pr-audit do #503, DIRECAO §3.5): com `prefers-reduced-motion`, tudo troca na hora.
// O fade de 200 ms do quadro de fundo também.

describe('PalcoSobreOQuadro — o fade respeita o movimento reduzido (D-1157)', () => {
  it('o canvas tira a transição com prefers-reduced-motion', () => {
    const html = renderToStaticMarkup(
      <PalcoSobreOQuadro videoRef={{ current: null }} chave="a.mp4">
        <span />
      </PalcoSobreOQuadro>,
    );
    const inicio = html.indexOf('<canvas');
    const tag = html.slice(inicio, html.indexOf('>', inicio));
    expect(tag).toContain('transition-opacity');
    expect(tag).toContain('motion-reduce:transition-none');
  });
});
