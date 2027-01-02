import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, expect, it, vi } from 'vitest';
import { useAplicarPalcoDoPreset } from '../usePalcoDoModal';

// Sem o palco do nível lido, o aplicador desistia calado e quem chama gravava o resto do preset. Agora
// ele responde `false`, e isso vale mesmo que um clique escape da trava do menu.

const gravar = vi.fn();
vi.mock('@tanstack/react-query', () => ({ useQueryClient: () => ({ invalidateQueries: vi.fn() }) }));
vi.mock('../palcoDoEscopo', () => ({
  usePalcoDoEscopo: () => ({ data: undefined }),
  useGravarPalcoDoEscopo: () => ({ mutate: gravar, isPending: false }),
}));
vi.mock('../useChannels', () => ({
  usePalcoDoCanalAtivo: () => ({ data: undefined }),
  useGravarPalco: () => ({ mutate: gravar, isPending: false }),
}));

let aplicar: ReturnType<typeof useAplicarPalcoDoPreset>;
function Sonda() {
  aplicar = useAplicarPalcoDoPreset('p1', 'c1');
  return null;
}

beforeEach(() => {
  gravar.mockClear();
  renderToStaticMarkup(<Sonda />);
});

it.each(['corte', 'projeto', 'global'] as const)('no nível %s, o preset com palco responde que não entrou', (nivel) => {
  expect(aplicar(nivel, { cards: { ocultos: ['conceito'] } }, 'compartilhada')).toBe(false);
  expect(gravar).not.toHaveBeenCalled();
});

it.each(['corte', 'projeto', 'global'] as const)('no nível %s, o preset sem palco segue, sem gravar palco', (nivel) => {
  expect(aplicar(nivel, undefined, 'compartilhada')).toBe(true);
  expect(gravar).not.toHaveBeenCalled();
});
