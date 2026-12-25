import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { Icon, NOMES_DE_ICONE, type IconName } from '../Icon';

// O lucide 1 tirou os ícones de marcas, e versões futuras podem tirar ou renomear
// outros. Aqui todo nome registrado é desenhado de verdade: o svg existe, tem traço
// dentro e obedece ao contrato do Icon (tamanho, traço, cor e leitor de tela).

const desenhar = (name: IconName, rotulo?: string) =>
  renderToStaticMarkup(<Icon name={name} size={16} rotulo={rotulo} />);
const abertura = (html: string) => html.match(/^<svg[^>]*>/)?.[0] ?? '';

describe('ícones registrados', () => {
  it.each(NOMES_DE_ICONE)('%s existe e desenha no padrão do app', (nome) => {
    const html = desenhar(nome);
    expect(html).toMatch(/<(?:path|circle|rect|line|polyline|polygon|ellipse) /);
    const svg = abertura(html);
    for (const atributo of [
      'width="16"',
      'height="16"',
      'viewBox="0 0 24 24"',
      'fill="none"',
      'stroke="currentColor"',
      'stroke-width="1.75"',
      'aria-hidden="true"',
    ]) {
      expect(svg).toContain(atributo);
    }
  });

  it.each(NOMES_DE_ICONE)('%s com rótulo fala no leitor de tela', (nome) => {
    const svg = abertura(desenhar(nome, 'Rótulo'));
    expect(svg).toContain('role="img"');
    expect(svg).toContain('aria-label="Rótulo"');
    expect(svg).not.toContain('aria-hidden');
  });
});

describe('ícone do YouTube, desenho do projeto', () => {
  it('é a moldura com o play, e não outro glifo no lugar', () => {
    const html = desenhar('youtube');
    expect(abertura(html)).toContain('lucide-youtube');
    expect(html.match(/<path /g)).toHaveLength(2);
    expect(html).toContain('d="m10 15 5-3-5-3z"');
  });
});
