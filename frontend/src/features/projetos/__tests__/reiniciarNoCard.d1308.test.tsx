import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { OverflowMenuItem } from '@/components/ui/overflow-menu';
import type { Projeto } from '@/types/models';
import { ProjetoCardAp } from '../ProjetoCardAp';
import { useItemReiniciar } from '../useReiniciarLive';
import { projeto } from './fixtures/projetoDaSala';

// D-1308 (issue #570): a live em erro não se reiniciava. O card só oferecia "Ver o que
// falhou", e o "Reiniciar falhados" da Biblioteca só pega a live sem vídeo. Agora o card
// da live em erro traz "Reiniciar", que pede ao backend para retomar da etapa que falhou.
//
// Sem DOM no ambiente de teste: o "⋯" é trocado por uma lista que mostra os rótulos, e o
// clique é a chamada do `onClick` do item.

const h = vi.hoisted(() => ({
  mutate: vi.fn(),
  notify: vi.fn(),
  itens: [] as OverflowMenuItem[],
}));

vi.mock('@/features/projetos/useProjetos', async (original) => ({
  ...(await original<typeof import('@/features/projetos/useProjetos')>()),
  useReiniciarLive: () => ({ mutate: h.mutate, isPending: false }),
}));
vi.mock('@/components/ui/toaster', async (original) => ({
  ...(await original<typeof import('@/components/ui/toaster')>()),
  useToast: () => ({ notify: h.notify }),
}));
vi.mock('@/components/ui/overflow-menu', () => ({
  OverflowMenu: ({ items }: { items: OverflowMenuItem[] }) => {
    h.itens = items;
    return <ul>{items.map((i) => <li key={i.label}>{i.label}</li>)}</ul>;
  },
}));

function cartao(p: Projeto) {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <ProjetoCardAp projeto={p} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function itemReiniciar(p: Projeto): OverflowMenuItem | null {
  let item: OverflowMenuItem | null = null;
  function Sonda() {
    item = useItemReiniciar(p);
    return null;
  }
  renderToStaticMarkup(<Sonda />);
  return item;
}

const emErro = projeto({ id: 'live-erro', status: 'erro', erro_msg: 'A transcrição foi interrompida.' });

beforeEach(() => {
  h.mutate.mockReset();
  h.notify.mockReset();
});

describe('D-1308 · Reiniciar no card da live em erro', () => {
  it('o card da live em erro oferece Reiniciar, primeiro no menu', () => {
    expect(cartao(emErro)).toContain('Reiniciar');
    expect(h.itens[0]?.label).toBe('Reiniciar');
  });

  it('a live que não está em erro não oferece Reiniciar', () => {
    expect(cartao(projeto({ status: 'analisado' }))).not.toContain('Reiniciar');
    expect(itemReiniciar(projeto({ status: 'baixando' }))).toBeNull();
  });

  it('o clique pede o reinício desta live e mostra o que o backend fez', () => {
    const item = itemReiniciar(emErro);
    item?.onClick?.();

    expect(h.mutate).toHaveBeenCalledTimes(1);
    const [id, callbacks] = h.mutate.mock.calls[0];
    expect(id).toBe('live-erro');
    callbacks.onSuccess({ projeto_id: 'live-erro', etapa: 'transcrever', message: 'Recomecei pela transcrição.' });
    expect(h.notify).toHaveBeenCalledWith('Recomecei pela transcrição.', { tone: 'success' });
  });

  it('a recusa do backend chega com a frase dele', () => {
    itemReiniciar(emErro)?.onClick?.();
    const [, callbacks] = h.mutate.mock.calls[0];
    callbacks.onError(new Error('O YouTube ainda não publicou a legenda.'));
    expect(h.notify).toHaveBeenCalledWith(expect.stringContaining('ainda não publicou a legenda'), { tone: 'error' });
  });

  it('o motivo da falha aparece ao passar o mouse', () => {
    expect(itemReiniciar(emErro)?.title).toBe('Falhou: A transcrição foi interrompida.');
  });
});
