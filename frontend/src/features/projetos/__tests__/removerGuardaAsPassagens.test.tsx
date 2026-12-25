import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import type { OverflowMenuItem } from '@/components/ui/overflow-menu';
import { ProjetoCardAp } from '../ProjetoCardAp';
import { projeto } from './fixtures/projetoDaSala';

// RN-15: antes de remover o projeto, o operador lê o que fica dos temas e quanto isso ocupa.

const h = vi.hoisted(() => ({ prever: vi.fn(), remover: vi.fn(), notify: vi.fn() }));
vi.mock('@/features/editor/api/temas', () => ({ temasApi: { preverPassagensDaLive: h.prever } }));
vi.mock('@/features/projetos/api', () => ({ projetosApi: { removerProjeto: h.remover } }));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: h.notify }) }));
vi.mock('@/components/ui/overflow-menu', () => ({
  OverflowMenu: ({ items }: { items: OverflowMenuItem[] }) =>
    items.map((i) => <button key={i.label} type="button" onClick={i.onClick}>{i.label}</button>),
}));
vi.mock('@/components/ui/confirm-dialog', async (original) => ({
  ...(await original<typeof import('@/components/ui/confirm-dialog')>()),
  ConfirmDialog: ({ pedido, onConfirm }: { pedido: { descricao?: string } | null; onConfirm: () => void }) =>
    pedido ? <div role="dialog">{pedido.descricao}<button type="button" onClick={onConfirm}>Confirmar</button></div> : null,
}));

const DE_SEMPRE = 'Esta ação não pode ser desfeita: o projeto e tudo o que ele carrega saem do app.';
const live = projeto({ id: 'p1', status: 'analisado' });

/** Clica em "Remover projeto" e devolve o que a confirmação diz; `confirmar` segue até o fim. */
async function remover({ confirmar = false } = {}): Promise<string> {
  const tela = montarComElementos(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter><ProjetoCardAp projeto={live} /></MemoryRouter>
    </QueryClientProvider>,
  );
  await assentar();
  await tela.disparar(tela.botao('Remover projeto'), 'onClick');
  await assentar();
  const [dialogo] = tela.achar((n) => n.props?.role === 'dialog');
  const dito = dialogo.textContent.replace('Confirmar', '');
  if (confirmar) {
    await tela.disparar(tela.botao('Confirmar'), 'onClick');
    await assentar();
  }
  await tela.limpar();
  return dito;
}

beforeEach(() => vi.clearAllMocks());

it('sem passagem guardada, a confirmação é a de sempre', async () => {
  h.prever.mockResolvedValue({ com_video: 0, sem_video: 0, espaco_mb: 0 });
  expect(await remover()).toBe(DE_SEMPRE);
  expect(h.prever).toHaveBeenCalledWith('p1');
  expect(h.remover).not.toHaveBeenCalled();
});

it('diz quantas passagens ficam e quanto devem ocupar', async () => {
  h.prever.mockResolvedValue({ com_video: 3, sem_video: 0, espaco_mb: 120.5 });
  expect(await remover()).toBe(`${DE_SEMPRE} 3 passagens guardadas para temas ficam com o vídeo: cerca de 120,5 MB no disco.`);
});

it('diz qual fica só com a fala', async () => {
  h.prever.mockResolvedValue({ com_video: 1, sem_video: 1, espaco_mb: 40 });
  expect(await remover()).toBe(
    `${DE_SEMPRE} 1 passagem guardada para um tema fica com o vídeo: cerca de 40 MB no disco.` +
      ' 1 passagem guardada fica só com a fala: o vídeo da live já não está no disco.',
  );
});

it('sem a previsão, ainda dá para remover e a tela diz que o guardado fica', async () => {
  h.prever.mockRejectedValue(new Error('caiu'));
  h.remover.mockResolvedValue({ message: 'ok' });
  expect(await remover({ confirmar: true })).toBe(`${DE_SEMPRE} O que você guardou para um tema fica com uma cópia do vídeo.`);
  expect(h.remover).toHaveBeenCalledWith('p1');
});

it('a remoção cancelada chega com o motivo', async () => {
  h.prever.mockResolvedValue({ com_video: 1, sem_video: 0, espaco_mb: 40 });
  h.remover.mockRejectedValue(new Error('Nada foi apagado: não deu para guardar o vídeo.'));
  await remover({ confirmar: true });
  expect(h.notify).toHaveBeenCalledWith(expect.stringContaining('Nada foi apagado'), { tone: 'error' });
});
