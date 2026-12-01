import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';

// D-1157 (pr-audit do #503): a chave do quadro de fundo identifica o corte, não o rascunho.
// "Início aqui", o intervalo manual e o Ctrl+Z mudam `inicioSeg` sem trocar de corte; se a
// chave dependesse dele, o fundo piscava e recapturava o quadro sob a agulha. A troca de
// corte já recria a tela (UmaTelaPorCorte, D-1033).

const chaves: string[] = [];
vi.mock('../PalcoSobreOQuadro', () => ({
  PalcoSobreOQuadro: ({ chave, children }: { chave: string; children: ReactNode }) => {
    chaves.push(chave);
    return <div>{children}</div>;
  },
}));

const { PlayerPanel } = await import('../PlayerPanel');

function chaveCom(src: string, inicioSeg: number, fimSeg = 400) {
  renderToStaticMarkup(<PlayerPanel src={src} inicioSeg={inicioSeg} fimSeg={fimSeg} />);
  return chaves.at(-1);
}

describe('PlayerPanel — a chave do quadro de fundo (D-1157)', () => {
  it('mexer no início ou no fim do corte não troca a chave', () => {
    const antes = chaveCom('/videos/p/c1/bruto.mp4', 10);
    expect(chaveCom('/videos/p/c1/bruto.mp4', 12.5)).toBe(antes);
    expect(chaveCom('/videos/p/c1/bruto.mp4', 12.5, 380)).toBe(antes);
  });

  it('outro vídeo é outra chave', () => {
    expect(chaveCom('/videos/p/c2/bruto.mp4', 10)).not.toBe(chaveCom('/videos/p/c1/bruto.mp4', 10));
  });
});
