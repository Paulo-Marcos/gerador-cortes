import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import { formatShortcut, type ShortcutBinding } from '@/shared/atalhos/shortcuts';
import type { Corte } from '@/types/models';
import { entrarNoFoco, storeDoFoco } from '@/upgrade/modoFoco';
import { UpgradeShell } from '@/upgrade/UpgradeShell';

// Issue 563: a página da Pós liga Ctrl+U e Shift+F, e o modo foco vale nela como no Bruto.

const h = vi.hoisted(() => ({
  ligados: [] as ShortcutBinding[],
  velocidade: { taxa: 1.5, diminuir: vi.fn(), aumentar: vi.fn(), alternar: vi.fn() },
  editor: {} as { velocidade?: unknown },
}));

vi.mock('@/shared/atalhos/shortcuts', async (original) => ({
  ...(await original<typeof import('@/shared/atalhos/shortcuts')>()),
  useShortcuts: (atalhos: ShortcutBinding[], ligado = true) => {
    if (ligado) h.ligados.push(...atalhos);
  },
}));
vi.mock('../useVelocidadeDaPos', () => ({ useVelocidadeDaPos: () => h.velocidade }));
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({
  useProjeto: () => ({ data: { titulo_live: 'Live' } }),
  useExportStatus: () => ({
    data: { cortes: [statusExportPendente({ corte_id: 'c1', numero: 1, titulo: 'Corte' })] },
    refetch: vi.fn(),
  }),
  useAbrirPasta: () => ({ mutate: vi.fn() }),
}));
vi.mock('@/features/editor/useRender', () => ({
  useRenderFinal: () => ({ renderFinal: {}, pipelineStatus: {}, pedir: vi.fn(), iniciar: vi.fn() }),
  useStudioUrl: () => ({ mutate: vi.fn() }),
}));
vi.mock('@/features/editor/useBruto', () => ({
  useGerarBruto: () => ({ mutate: vi.fn() }),
  useStatusBruto: () => ({ data: undefined }),
}));
vi.mock('@/features/editor/useCortes', () => {
  const corte = { id: 'c1', projeto_id: 'p1', numero: 1, titulo_proposto: 'Corte', status: 'aprovado', desvios: [] } as unknown as Corte;
  return {
    useCorte: () => ({ data: corte }),
    useCortesProjeto: () => ({ data: [corte] }),
    useAtualizarCorte: () => ({ mutate: vi.fn() }),
    useToggleFire: () => ({ mutate: vi.fn() }),
  };
});
vi.mock('@/features/editor/fase2/EditorFase2', () => ({
  EditorFase2: (props: { velocidade?: unknown }) => {
    h.editor = props;
    return <p>editor-da-pos</p>;
  },
}));
vi.mock('@/features/metadata/MetadadosDoCorteModal', () => ({ MetadadosDoCorteModal: () => null, statusMinimo: () => ({}) }));
vi.mock('@/features/editor/BancadaChrome', () => ({ BancadaChrome: () => null }));

const { ScenesPostProductionPage } = await import('../ScenesPostProductionPage');
const ROTA = '/projetos/p1/post-production?corte=c1';

function emHtml(filho: ReactNode) {
  h.ligados = [];
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { enabled: false } } })}>
      <ToastProvider>
        <TooltipProvider>
          <MemoryRouter initialEntries={[ROTA]}>{filho}</MemoryRouter>
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
}
const pagina = () =>
  emHtml(
    <Routes>
      <Route path="/projetos/:id/post-production" element={<ScenesPostProductionPage />} />
    </Routes>,
  );
const apertar = (tecla: string) => h.ligados.find((a) => formatShortcut(a) === tecla)!.action();

afterEach(() => storeDoFoco.zerar());

describe('os atalhos ligados na página', () => {
  it('Ctrl+U alterna a velocidade, e o player recebe a mesma velocidade', () => {
    pagina();
    apertar('Ctrl+U');
    expect(h.velocidade.alternar).toHaveBeenCalledOnce();
    expect(h.editor.velocidade).toBe(h.velocidade);
  });

  it('Ctrl+J e Ctrl+K continuam', () => {
    pagina();
    apertar('Ctrl+J');
    apertar('Ctrl+K');
    expect(h.velocidade.diminuir).toHaveBeenCalledOnce();
    expect(h.velocidade.aumentar).toHaveBeenCalledOnce();
  });

  it('Shift+F entra e sai do modo foco', () => {
    pagina();
    apertar('Shift+F');
    expect(storeDoFoco.ler().ativo).toBe(true);
    apertar('Shift+F');
    expect(storeDoFoco.ler().ativo).toBe(false);
  });
});

describe('o que some no modo foco', () => {
  it('a faixa de pendências do corte sai; o editor fica', () => {
    expect(pagina()).toContain('Metadados');
    storeDoFoco.aplicar(entrarNoFoco);
    const html = pagina();
    expect(html).not.toContain('Metadados');
    expect(html).toContain('editor-da-pos');
  });

  it('a casca some também na Pós', () => {
    const casca = () => emHtml(<UpgradeShell><p>conteudo-da-pos</p></UpgradeShell>);
    expect(casca()).toContain('<aside');
    storeDoFoco.aplicar(entrarNoFoco);
    const html = casca();
    expect(html).toContain('conteudo-da-pos');
    expect(html).not.toContain('<aside');
    expect(html).not.toContain('<header');
  });
});
