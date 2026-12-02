import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { PlayerPanel } from '../PlayerPanel';

// D-1157 (DIRECAO §7.3): o palco é o quadro centrado sobre o próprio quadro desfocado,
// parado. Antes da captura (e se ela falhar) o fundo é o liso de hoje: o canvas nasce apagado.

const html = renderToStaticMarkup(<PlayerPanel src="/videos/p/bruto.mp4" inicioSeg={10} fimSeg={400} />);

describe('PlayerPanel — o palco sobre o quadro parado (D-1157)', () => {
  it('desenha o quadro de fundo num canvas decorativo, atrás do vídeo', () => {
    const canvas = html.indexOf('<canvas');
    expect(canvas).toBeGreaterThan(-1);
    expect(canvas).toBeLessThan(html.indexOf('<video'));
    expect(html).toMatch(/<div[^>]*aria-hidden="true"[^>]*><canvas/);
  });

  it('o canvas nasce apagado: sem captura, o fundo é o liso de hoje', () => {
    const tag = html.slice(html.indexOf('<canvas'), html.indexOf('>', html.indexOf('<canvas')));
    expect(tag).not.toContain('data-pronto');
    expect(tag).toContain('opacity-0');
    expect(tag).toContain('data-[pronto]:opacity-100');
  });

  it('desfoca com filter no próprio canvas, nunca com backdrop-filter', () => {
    const tag = html.slice(html.indexOf('<canvas'), html.indexOf('>', html.indexOf('<canvas')));
    expect(tag).toMatch(/\bblur-/);
    expect(html).not.toMatch(/backdrop/);
  });
});
