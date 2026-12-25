import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import { Dialog } from '../dialog';
import { ToastViewport } from '../toaster';

// O aviso mora fora da caixa do diálogo, e o Radix lê o clique nele como clique fora: fechar
// o erro fechava também o formulário que falhou. O clique de verdade se confere no `e2e`.

type Interacao = { target: unknown; preventDefault: () => void };
const h = vi.hoisted(() => ({ fora: (() => {}) as (evento: Interacao) => void }));
vi.mock('@radix-ui/react-dialog', async () => ({
  ...(await import('./radixDeMentira')),
  Content: ({ onInteractOutside }: { onInteractOutside: typeof h.fora }) => {
    h.fora = onInteractOutside;
    return null;
  },
}));

it.each([
  ['num aviso', true],
  ['no véu', false],
])('o clique %s segura o diálogo aberto? %s', (_, noAviso) => {
  renderToStaticMarkup(<Dialog open onClose={() => {}} title="Novo canal" />);
  const preventDefault = vi.fn();
  h.fora({ target: { closest: (s: string) => (noAviso && s === '[data-aviso]' ? {} : null) }, preventDefault });
  expect(preventDefault).toHaveBeenCalledTimes(noAviso ? 1 : 0);
});

it('cada aviso leva a marca que o diálogo procura', () => {
  const aviso = { id: 'a', message: 'Falhou.', tone: 'error' as const };
  expect(renderToStaticMarkup(<ToastViewport toasts={[aviso]} onDismiss={() => {}} />)).toContain('data-aviso');
});
