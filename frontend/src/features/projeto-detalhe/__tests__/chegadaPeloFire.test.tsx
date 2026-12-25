import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { dosTipo } from '@/features/editor/__tests__/telaSemDom';
import { linhaDoCortePath } from '@/features/post-production/postProductionNavigation';
import type { Corte, StatusCorte } from '@/types/models';
import { BotaoDosRiscados, type RiscadosDaTela } from '../BotaoDosRiscados';
import { CorteLinhaAp } from '../CorteLinhaAp';
import { useFocoDaLinhaNaUrl } from '../useFocoDaLinhaNaUrl';

// Quem vem do Fire clica na seta "Voltar" do topo, que é o mesmo elemento nas duas telas e
// segue com o foco depois da navegação. A linha do corte precisa tomá-lo, riscado ou não.

const h = vi.hoisted(() => ({
  cortes: [] as unknown[],
  mutacao: () => ({ mutate: () => undefined, isPending: false }),
}));

vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: () => undefined,
}));
vi.mock('@/upgrade/medidas', async (original) => ({
  ...(await original<typeof import('@/upgrade/medidas')>()),
  useJanelaMin: () => false,
}));
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({
  useProjeto: () => ({ data: { id: 'p1', status: 'analisado', titulo_live: 'Live', duracao_segundos: 3600 }, refetch: vi.fn() }),
  useExportStatus: () => ({ data: { cortes: [] }, refetch: vi.fn() }),
  useProjetoProgressoWS: () => ({}),
  useAbrirPastaProjeto: h.mutacao,
  useRefazerTranscricao: h.mutacao,
  useAnalisarDesviosTodos: () => ({ disparar: vi.fn(), disparado: false }),
  useUploadYouTube: h.mutacao,
  useMarcarPublicadoYouTube: h.mutacao,
  useLiberarPublicacao: h.mutacao,
}));
vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<typeof import('@/features/editor/useCortes')>()),
  useCortesProjeto: () => ({ data: h.cortes, isError: false, error: null, refetch: vi.fn() }),
  useReordenarCortes: h.mutacao,
}));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: vi.fn() }) }));
vi.mock('@/features/diarizacao/useDiarizacao', () => ({ useAnaliseClaudeEmAndamento: () => false }));
vi.mock('@/hooks/useWarmupWaveforms', () => ({ useWarmupWaveforms: () => undefined }));
vi.mock('@/features/channels/useChannels', () => ({ useCanais: () => ({ data: { canais: [] } }) }));

const { default: WorkspaceProjetoPage } = await import('../WorkspaceProjetoPage');

const corte = (id: string, numero: number, status: StatusCorte) =>
  ({ id, numero, titulo_proposto: id, status, is_fire: true, inicio_seg: numero * 600, fim_seg: numero * 600 + 300 }) as unknown as Corte;

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  limpar = async () => undefined;
});

let elementos: Record<string, HTMLElement>;
beforeEach(() => {
  h.cortes = [corte('c1', 1, 'aprovado'), corte('c2', 2, 'rejeitado')];
  elementos = {};
});

/** A linha de verdade só no que interessa aqui: nasce e morre com a lista, e usa o hook do foco. */
function Linha({ id }: { id: string }) {
  const ref = useFocoDaLinhaNaUrl(id);
  elementos[id] ??= {
    focus: vi.fn(() => Object.assign(document, { activeElement: elementos[id] })),
    scrollIntoView: vi.fn(),
  } as unknown as HTMLElement;
  ref.current = elementos[id];
  return null;
}

let vez = 0;
async function virDoFire(alvo: string) {
  let arvore: ReturnType<typeof WorkspaceProjetoPage>;
  function Tela() {
    arvore = WorkspaceProjetoPage();
    return dosTipo(arvore, CorteLinhaAp).map((l) => {
      const id = (l.props.status as { corte_id: string }).corte_id;
      return <Linha key={id} id={id} />;
    });
  }
  vez += 1;
  const roteador = createMemoryRouter(
    [{ path: '/projetos/:id', element: <Tela /> }, { path: '*', element: null }],
    { initialEntries: [{ pathname: '/shorts/f1', key: `fire-${vez}` }] },
  );
  ({ limpar } = montar(<RouterProvider router={roteador} />));
  const voltar = { tagName: 'A' };
  Object.assign(document, { body: {}, activeElement: voltar });
  await assentar();
  await roteador.navigate(linhaDoCortePath('p1', alvo));
  await assentar();
  return {
    alternar: async () => {
      (dosTipo(arvore, BotaoDosRiscados)[0].props as unknown as RiscadosDaTela).alternar();
      await assentar();
    },
  };
}

describe('vir do Fire com a seta "Voltar" focada', () => {
  it.each(['c1', 'c2'])('o corte %s (vivo ou riscado) toma o foco e vem para o centro da tela', async (alvo) => {
    await virDoFire(alvo);
    expect(document.activeElement).toBe(elementos[alvo]);
    expect(elementos[alvo].scrollIntoView).toHaveBeenCalledWith({ block: 'center' });
  });

  it('ocultar e mostrar de novo não rouba o foco do botão', async () => {
    const tela = await virDoFire('c2');
    const botao = { tagName: 'BUTTON' };
    Object.assign(document, { activeElement: botao });
    await tela.alternar();
    await tela.alternar();
    expect(document.activeElement).toBe(botao);
    expect(elementos.c2.focus).toHaveBeenCalledOnce();
  });
});
