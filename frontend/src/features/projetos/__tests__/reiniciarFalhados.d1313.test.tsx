import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useReiniciarFalhadosComAviso } from '../useReiniciarLive';

// D-1313: o "Reiniciar falhados" passou a retomar cada live pela etapa dela, e não só o
// download. A tela deixa de montar a frase por conta própria ("N download(s)…") e diz o
// que o backend fez.

const h = vi.hoisted(() => ({ mutate: vi.fn(), notify: vi.fn() }));

vi.mock('@/features/projetos/useProjetos', async (original) => ({
  ...(await original<typeof import('@/features/projetos/useProjetos')>()),
  useReiniciarFalhados: () => ({ mutate: h.mutate, isPending: false }),
}));
vi.mock('@/components/ui/toaster', async (original) => ({
  ...(await original<typeof import('@/components/ui/toaster')>()),
  useToast: () => ({ notify: h.notify }),
}));

function clicar() {
  let reiniciar = () => {};
  function Sonda() {
    reiniciar = useReiniciarFalhadosComAviso();
    return null;
  }
  renderToStaticMarkup(<Sonda />);
  reiniciar();
  return h.mutate.mock.calls[0][1];
}

beforeEach(() => {
  h.mutate.mockReset();
  h.notify.mockReset();
});

describe('D-1313 · o aviso do "Reiniciar falhados"', () => {
  it('diz o que o backend retomou', () => {
    const frase = 'Retomei 2 lives (1 pelo download, 1 pela análise).';
    clicar().onSuccess({ message: frase, total: 2, ids: ['a', 'b'] });

    expect(h.notify).toHaveBeenCalledWith(frase, { tone: 'success' });
  });

  it('sem nada retomado, o motivo chega como informação', () => {
    const frase = 'Não deu para retomar 1. Live muda: O YouTube ainda não publicou a legenda.';
    clicar().onSuccess({ message: frase, total: 0, ids: [] });

    expect(h.notify).toHaveBeenCalledWith(frase, { tone: 'info' });
  });

  // O pedido espera o download das legendas: pode levar dezenas de segundos.
  it('avisa na hora que começou e ignora o segundo clique até acabar', () => {
    let reiniciar = () => {};
    function Sonda() {
      reiniciar = useReiniciarFalhadosComAviso();
      return null;
    }
    renderToStaticMarkup(<Sonda />);
    reiniciar();
    reiniciar();

    expect(h.mutate).toHaveBeenCalledTimes(1);
    expect(h.notify).toHaveBeenCalledWith('Reiniciando as lives em erro…', { tone: 'info' });

    h.mutate.mock.calls[0][1].onSettled();
    reiniciar();
    expect(h.mutate).toHaveBeenCalledTimes(2);
  });

  it('a falha do pedido fala em reiniciar, não em baixar', () => {
    clicar().onError(undefined);

    expect(h.notify).toHaveBeenCalledWith('Não deu para reiniciar as lives.', { tone: 'error' });
  });
});
