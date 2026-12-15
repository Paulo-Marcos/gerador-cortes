import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';

async function renderizar(gravado: string | null) {
  vi.stubGlobal('window', {
    localStorage: {
      getItem: (k: string) => (k === 'upgrade-theme' ? gravado : null),
      setItem: () => {},
    },
    matchMedia: () => ({ matches: true, addEventListener: () => {} }),
    addEventListener: () => {},
    removeEventListener: () => {},
  });
  vi.resetModules();
  const { AparenciaDaCasca } = await import('../AparenciaDaCasca');
  return renderToStaticMarkup(createElement(AparenciaDaCasca));
}

// Junta os nós de texto; apagar tags com `replace` o CodeQL acusa como saneamento.
const textoDe = (marcacao: string) => [...marcacao.matchAll(/>([^<]+)</g)].map((m) => m[1]).join('');

/** As opções do Segmented: `role="radio"`, com a escolhida em `aria-checked`. */
const radios = (html: string) =>
  (html.match(/<button\b[\s\S]*?<\/button>/g) ?? [])
    .filter((b) => b.includes('role="radio"'))
    .map((b) => ({ texto: textoDe(b), ativo: b.includes('aria-checked="true"') }));

afterEach(() => vi.unstubAllGlobals());

describe('AparenciaDaCasca · o cartão Tema', () => {
  it('oferece Ardósia, Névoa, Cinza 18% e Auto, e marca a escolha salva', async () => {
    const html = await renderizar('auto');
    const tema = radios(html).filter((b) => ['Ardósia', 'Névoa', 'Cinza 18%', 'Auto'].includes(b.texto));
    expect(tema.map((b) => b.texto)).toEqual(['Ardósia', 'Névoa', 'Cinza 18%', 'Auto']);
    expect(tema.filter((b) => b.ativo).map((b) => b.texto)).toEqual(['Auto']);
  });

  it('paleta antiga salva abre marcada no degrau novo', async () => {
    const html = await renderizar('papel');
    expect(html).toMatch(/aria-checked="true"[^>]*>(?:(?!<\/button>).)*Névoa/);
  });

  it('não tem mais o seletor de cor de acento', async () => {
    const html = await renderizar(null);
    expect(html).not.toContain('Cor de acento');
    // O único grupo de rádios é o do Tema, com quatro opções: não há um segundo, de cores.
    expect(html.match(/role="radiogroup"[^>]*>/g)).toEqual([
      expect.stringContaining('aria-label="Tema"'),
    ]);
    expect(radios(html)).toHaveLength(4);
  });
});
