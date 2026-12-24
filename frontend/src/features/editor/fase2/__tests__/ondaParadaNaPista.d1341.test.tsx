import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import { elementos } from '../../__tests__/telaSemDom';
import { PistaDeCenas } from '../PistasDaLinhaDoTempo';

// D-1341: a pista renderiza a cada quadro do player; a onda (~220 barras) só depende do áudio.

const props = (barras: number[]) => ({
  pistaRef: { current: null },
  cenas: [],
  barras,
  podeNavegar: true,
  readOnly: true,
  duracao: 60,
  onSeek: vi.fn(),
  aoClicarNoFundo: vi.fn(),
  aoApertarNoFundo: vi.fn(),
  segundosSob: () => 0,
});

it('a onda é um componente memorizado que só recebe as barras', () => {
  const barras = [0.2, 0.8];
  const onda = elementos(PistaDeCenas(props(barras))).find((e) => 'barras' in e.props)!;
  expect((onda.type as { $$typeof?: symbol }).$$typeof).toBe(Symbol.for('react.memo'));
  expect(onda.props).toEqual({ barras });
  expect(renderToStaticMarkup(onda)).toContain('aria-hidden');
});
