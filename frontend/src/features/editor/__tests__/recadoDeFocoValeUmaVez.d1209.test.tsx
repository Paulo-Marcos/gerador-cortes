import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { rawEditorPath } from '@/features/post-production/postProductionNavigation';
import { UmaTelaPorCorte } from '@/upgrade/UmaTelaPorCorte';
import { CabecalhoDoCorte } from '../CabecalhoDoCorte';
import { consumirPedidoDeFoco, pedirFocoNoTitulo } from '../focoNoCorte';
import { useEditorPage } from '../useEditorPage';
import { montarComFoco, type No } from './domComFoco';
import { assentar } from './domMinimo';

// D-1209: o recado "leve o foco ao título deste corte" (D-1201) mora fora da tela.
// Se ele não for apagado, uma abertura que ninguém pediu para focar toma o foco.

const h = vi.hoisted(() => {
  const corteDe = (id: string, numero: number) => ({
    id,
    numero,
    projeto_id: 'p1',
    status: 'proposto',
    titulo_proposto: `Corte ${id}`,
    inicio_seg: numero * 600,
    fim_seg: numero * 600 + 300,
    desvios: [],
    motivo_riscado: [],
  });
  return {
    cortes: [corteDe('a', 1), corteDe('b', 2), corteDe('c', 3)],
    /** Com `true`, salvar o ajuste falha, e o editor cancela a troca de corte. */
    salvarFalha: false,
    salvou: 0,
    mutacao: () => ({ mutate: vi.fn(), mutateAsync: vi.fn(), isPending: false }),
  };
});

vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({
  useAbrirPasta: h.mutacao,
  useExportStatus: () => ({ data: { cortes: [] } }),
  useProjeto: () => ({ data: { titulo_live: 'Live' } }),
}));
vi.mock('@/features/settings', () => ({
  useContextoCorte: () => ({ antesSeg: 0, depoisSeg: 0 }),
  useVelocidadePlayerPadrao: () => 1,
}));
vi.mock('@/features/channels/useMotivosDeExclusao', () => ({ useMotivosVisiveis: () => [] }));
vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<typeof import('@/features/editor/useCortes')>()),
  useAdicionarDesvio: h.mutacao,
  useAtualizarCorte: () => ({
    ...h.mutacao(),
    // Responde num turno seguinte, como a rede.
    mutate: (_ajustes: unknown, aoFim: { onSuccess: () => void; onError: (erro: Error) => void }) =>
      setTimeout(() => {
        h.salvou += 1;
        if (h.salvarFalha) aoFim.onError(new Error('sem rede'));
        else aoFim.onSuccess();
      }, 0),
  }),
  useCorte: (id: string) => ({ data: h.cortes.find((c) => c.id === id), isLoading: false, isError: false }),
  useCortesProjeto: () => ({ data: h.cortes, isLoading: false, isError: false }),
  useDividirCorte: h.mutacao,
  useJuntarCortes: h.mutacao,
  useSincronizarTranscricao: h.mutacao,
  useToggleFire: h.mutacao,
  useToggleLeitura: h.mutacao,
}));
vi.mock('@/features/editor/useBruto', () => ({
  avisarSeBrutoOcupado: () => false,
  useGerarBruto: h.mutacao,
  useStatusBruto: () => ({ data: undefined, dataUpdatedAt: 0 }),
}));
vi.mock('@/features/editor/useGeracoesDaIa', () => ({
  useGerarMetadadosClaude: h.mutacao,
  useGerarTrechosClaude: h.mutacao,
  useStatusMetadadosClaude: () => undefined,
  useTrechosClaudeEmAndamento: () => false,
}));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: vi.fn(), dismiss: vi.fn() }) }));
vi.mock('@/components/ui/confirm-dialog', () => ({ useConfirmacao: () => ({ pedir: vi.fn() }) }));
vi.mock('@/shared/atalhos/shortcuts', () => ({ useShortcuts: () => undefined }));
vi.mock('../useTrechosRiscados', () => ({ useTrechosRiscados: () => ({ riscar: vi.fn() }) }));

let editor: ReturnType<typeof useEditorPage>;

function Tela() {
  editor = useEditorPage();
  if (!editor.corte) return null;
  return (
    <CabecalhoDoCorte
      projetoId="p1"
      tituloLive="Live"
      duracaoLiveSeg={3600}
      cortes={editor.cortes}
      corte={editor.corte}
      caminhoDoCorte={(c) => rawEditorPath('p1', c.id)}
    />
  );
}

let limpar: () => Promise<void> = async () => undefined;
beforeEach(() => {
  consumirPedidoDeFoco('nenhum');
  h.salvarFalha = false;
  h.salvou = 0;
});
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

async function abrir(corteId: string) {
  const roteador = createMemoryRouter(
    [{ path: '/projetos/:id/cortes/:corteId', element: <UmaTelaPorCorte><Tela /></UmaTelaPorCorte> }],
    { initialEntries: [`/projetos/p1/cortes/${corteId}`] },
  );
  const montada = montarComFoco(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={roteador} />
    </QueryClientProvider>,
  );
  limpar = montada.limpar;
  const { documento } = montada;
  const foco = () => `${documento.activeElement.nodeName} ${documento.activeElement.textContent}`;
  /** Espera a tela daquele corte montar e os efeitos dela rodarem. */
  const abriu = async (id: string) => {
    const montou = () =>
      roteador.state.location.pathname.endsWith(`/${id}`) &&
      !!documento.body.achar((n: No) => n.nodeName === 'H2' && n.textContent === `Corte ${id}`);
    await vi.waitFor(() => expect(montou()).toBe(true), { timeout: 4000, interval: 5 });
    await assentar();
  };
  /** Abre um corte como um link de outra tela: ninguém pede o foco. */
  const seguirLink = async (id: string) => {
    await roteador.navigate(rawEditorPath('p1', id));
  };
  await abriu(corteId);
  const focado = () => documento.activeElement.nodeName;
  return { documento, foco, focado, abriu, seguirLink, roteador };
}

const tecla = (descricao: string) => editor.bindings.find((b) => b.description === descricao)!.action();

describe('D-1209 · o recado de foco vale uma vez só', () => {
  it('o cabeçalho do corte pedido leva o foco uma vez; o mesmo corte, de novo, não', () => {
    pedirFocoNoTitulo('a');
    expect(consumirPedidoDeFoco('a')).toBe(true);
    expect(consumirPedidoDeFoco('a')).toBe(false);
  });

  it('o cabeçalho de outro corte também gasta o recado', () => {
    pedirFocoNoTitulo('b');
    expect(consumirPedidoDeFoco('a')).toBe(false);
    expect(consumirPedidoDeFoco('b')).toBe(false);
  });

  it('na tela: depois do K, voltar ao mesmo corte por um link não toma o foco', async () => {
    const tela = await abrir('a');
    tecla('Próximo corte');
    await tela.abriu('b');
    expect(tela.foco()).toBe('H2 Corte b');

    await tela.seguirLink('a');
    await tela.abriu('a');
    await tela.seguirLink('b');
    await tela.abriu('b');

    expect(tela.focado()).toBe('BODY');
  });
});

describe('D-1209 · a troca cancelada não deixa recado para depois', () => {
  it('o K cancelado porque o salvamento falhou: o link para aquele corte, depois, não toma o foco', async () => {
    const tela = await abrir('a');
    editor.patchDirty({ inicio_seg: 601 });
    await vi.waitFor(() => expect(editor.isDirty).toBe(true));
    // O `useBlocker` só passa a bloquear no efeito que vem depois deste render.
    await assentar();

    h.salvarFalha = true;
    tecla('Próximo corte');
    await vi.waitFor(() => expect(h.salvou).toBe(1));
    await assentar();
    expect(tela.roteador.state.location.pathname).toBe('/projetos/p1/cortes/a');

    h.salvarFalha = false;
    await tela.seguirLink('b');
    await tela.abriu('b');

    expect(h.salvou).toBe(2);
    expect(tela.focado()).toBe('BODY');
  });
});
