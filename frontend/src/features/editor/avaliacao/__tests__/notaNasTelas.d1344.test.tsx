import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import type { Corte } from '@/types/models';
import { usePontoInicial } from '../../fase1/pontoInicial';

// D-1344: os fios. A nota está na faixa do Bruto e na Pós, com o que cada tela entrega a
// ela, e o `?ponto=` do endereço chega à bancada do editor.

type PropsDaNota = { projetoId: string; corteId: string; brutoPronto: boolean; onIrAoPonto?: (s: number) => void };
const h = vi.hoisted(() => ({
  nota: null as PropsDaNota | null,
  ponto: undefined as number | undefined,
  irPara: vi.fn(),
  raw: true,
  corte: {
    id: 'c1',
    projeto_id: 'p1',
    numero: 1,
    titulo_proposto: 'Corte',
    status: 'aprovado',
    inicio_seg: 600,
    fim_seg: 900,
    desvios: [],
    motivo_riscado: [],
    cenas_remotion: [],
  } as unknown as Corte,
}));

vi.mock('../NotaDoBruto', () => ({
  NotaDoBruto: (props: PropsDaNota) => {
    h.nota = props;
    return <i>nota do bruto</i>;
  },
}));
vi.mock('../../fase1/EditorComPartes', () => ({
  EditorComPartes: () => {
    h.ponto = usePontoInicial();
    return null;
  },
}));
vi.mock('../../BancadaChrome', () => ({ BancadaChrome: ({ children }: { children?: ReactNode }) => <>{children}</> }));
vi.mock('../../ShortcutsHelpModal', () => ({ ShortcutsHelpModal: () => null }));
vi.mock('../../CabecalhoDoCorte', () => ({ CabecalhoDoCorte: () => null }));
vi.mock('../../temas/GuardarParaTema', () => ({ GuardarParaTema: () => null }));
vi.mock('../../temas/LinkDosTemas', () => ({ LinkDosTemas: () => null }));
vi.mock('../../fase2/EditorFase2', () => ({ EditorFase2: () => null }));
vi.mock('@/features/metadata/MetadadosDoCorteModal', () => ({
  MetadadosDoCorteModal: () => null,
  statusMinimo: () => ({}),
}));
vi.mock('@/features/settings', () => ({ useVelocidadePlayerPadrao: () => 1 }));
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({
  useProjeto: () => ({ data: { titulo_live: 'Live' } }),
  useExportStatus: () => ({ data: { cortes: [{ corte_id: 'c1' }] }, isLoading: false, isError: false, refetch: vi.fn() }),
  useAbrirPasta: () => ({ mutate: vi.fn(), isPending: false }),
}));
vi.mock('../../useRender', () => ({
  useRenderFinal: () => ({
    renderFinal: { isPending: false },
    pipelineStatus: { data: { fases: { raw: h.raw, grade: false, overlays: false, compose: false, encode: false } } },
    marcado: false,
    rodando: false,
    progresso: 0,
    pedir: vi.fn(),
    iniciar: vi.fn(),
  }),
  useStudioUrl: () => ({ mutate: vi.fn() }),
}));
vi.mock('../../useCortes', async (original) => ({
  ...(await original<typeof import('../../useCortes')>()),
  useCorte: () => ({ data: h.corte, isLoading: false, isError: false }),
  useCortesProjeto: () => ({ data: [h.corte], isLoading: false, isError: false }),
  useAtualizarCorte: () => ({ mutate: vi.fn(), isPending: false }),
  useToggleFire: () => ({ mutate: vi.fn(), isPending: false }),
}));
vi.mock('../../useBruto', async (original) => ({
  ...(await original<typeof import('../../useBruto')>()),
  useGerarBruto: () => ({ mutate: vi.fn(), isPending: false }),
  useStatusBruto: () => ({ data: { status: h.raw ? 'pronto' : 'idle' } }),
}));
vi.mock('../../useEditorPage', () => {
  const mutacao = () => Object.assign(vi.fn(), { mutate: vi.fn(), isPending: false, data: undefined });
  const estado: Record<string, unknown> = {
    projetoId: 'p1',
    corteId: 'c1',
    corte: h.corte,
    corteUI: h.corte,
    cortes: [h.corte],
    corteQuery: { isLoading: false, isError: false },
    cortesQuery: { isLoading: false, isError: false },
    projeto: { data: { titulo_live: 'Live' } },
    contextoCorte: { antesSeg: 0, depoisSeg: 0 },
    waveformWindowRef: { current: null },
    waveformRefreshKey: 0,
    statusBruto: { data: undefined },
    exportStatusQ: { data: { cortes: [] } },
    brutoStatusAtual: 'idle',
    brutoMutationPendenteNoCorteAtual: false,
    brutoPronto: true,
    isDirty: false,
    liquidoSeg: 280,
    currentTime: 0,
    intervaloAberto: false,
    previousCut: null,
    nextCut: null,
    riscar: { riscarCorte: vi.fn(), bloqueio: null },
    confirmacao: { pedido: null, cancelar: vi.fn(), confirmar: vi.fn() },
    onSeekTimeline: h.irPara,
  };
  return { useEditorPage: () => new Proxy(estado, { get: (alvo, k: string) => (k in alvo ? alvo[k] : mutacao()) }) };
});

const { EditorPage } = await import('../../EditorPage');
const { ScenesPostProductionPage } = await import('@/features/post-production/ScenesPostProductionPage');

function desenhar(endereco: string) {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { enabled: false } } })}>
      <ToastProvider>
        <TooltipProvider>
          <MemoryRouter initialEntries={[endereco]}>
            <Routes>
              <Route path="/projetos/:id/cortes/:corteId" element={<EditorPage />} />
              <Route path="/projetos/:id/post-production" element={<ScenesPostProductionPage />} />
            </Routes>
          </MemoryRouter>
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => Object.assign(h, { nota: null, ponto: undefined, raw: true }));

describe('D-1344 · a nota no Bruto e na Pós', () => {
  it('no Bruto, fica na faixa de tempos, ao lado do líquido, e move o player da própria tela', () => {
    const html = desenhar('/projetos/p1/cortes/c1?fase=1');
    expect(html.indexOf('nota do bruto')).toBeGreaterThan(-1);
    expect(html.indexOf('nota do bruto')).toBeLessThan(html.indexOf('Líquido (sem trechos)'));
    expect(h.nota).toMatchObject({ projetoId: 'p1', corteId: 'c1', brutoPronto: true });
    expect(h.nota!.onIrAoPonto).toBe(h.irPara);
  });

  it('na Pós, fica antes de Metadados e sem player próprio: quem leva é o endereço', () => {
    const html = desenhar('/projetos/p1/post-production?corte=c1');
    expect(html.indexOf('nota do bruto')).toBeGreaterThan(-1);
    expect(html.indexOf('nota do bruto')).toBeLessThan(html.lastIndexOf('Metadados'));
    expect(h.nota).toMatchObject({ projetoId: 'p1', corteId: 'c1', brutoPronto: true });
    expect(h.nota!.onIrAoPonto).toBeUndefined();
  });

  it('a Pós sem o bruto em disco diz isso à nota', () => {
    h.raw = false;
    desenhar('/projetos/p1/post-production?corte=c1');
    expect(h.nota!.brutoPronto).toBe(false);
  });

  it('o ponto do endereço chega à bancada; sem ele, o vídeo abre no início do corte', () => {
    desenhar('/projetos/p1/cortes/c1?fase=1&ponto=712.5');
    expect(h.ponto).toBe(712.5);
    desenhar('/projetos/p1/cortes/c1?fase=1');
    expect(h.ponto).toBeUndefined();
  });
});
