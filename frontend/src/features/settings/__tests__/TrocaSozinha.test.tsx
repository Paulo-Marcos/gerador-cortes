import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { TrocaSozinha } from '../IaPorEtapa';

// RN-90: a opção do canal para desligar a troca de IA.

const desenhar = (ligada: boolean) =>
  renderToStaticMarkup(<TrocaSozinha ligada={ligada} salvando={false} onMudar={vi.fn()} />);

describe('TrocaSozinha', () => {
  it('mostra o estado gravado', () => {
    expect(desenhar(true)).toContain('aria-checked="true"');
    expect(desenhar(false)).toContain('aria-checked="false"');
  });

  it('diz que o clique numa IA pelo nome não troca', () => {
    expect(desenhar(true)).toContain('só ela atende');
  });
});
