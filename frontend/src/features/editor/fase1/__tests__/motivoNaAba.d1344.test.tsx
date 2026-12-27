import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { TooltipProvider } from '@/components/ui/tooltip';
import { ToastProvider } from '@/components/ui/toaster';
import { clicar, montarComFoco } from '../../__tests__/domComFoco';
import { assentar } from '../../__tests__/domMinimo';
import { avaliacaoBrutoKey } from '../../avaliacao/useAvaliacaoBruto';
import { RightTabsPanel } from '../RightTabsPanel';

// D-1344: a aba Avaliação do Bruto também leva ao ponto, não só o modal das estrelas.

vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<typeof import('@/features/editor/useCortes')>()),
  useCorte: () => ({ data: { projeto_id: 'p1' } }),
}));
vi.mock('@/features/diarizacao/useDiarizacao', async (original) => ({
  ...(await original<typeof import('@/features/diarizacao/useDiarizacao')>()),
  useFalantes: () => ({ data: { falantes: {} } }),
  useDiarizarCorte: () => ({ mutate: vi.fn(), isPending: false }),
}));
vi.mock('@/components/ui/acao-de-ia', () => ({ AcaoDeIa: () => null }));
// O DOM mínimo não tem `querySelector`, e a dica só precisa dele para saber onde se pendurar.
vi.mock('@/lib/containerDoPortal', () => ({ containerDoPortal: () => undefined }));

let tela: ReturnType<typeof montarComFoco> | null = null;
afterEach(async () => {
  await tela?.limpar();
  tela = null;
});

describe('D-1344 · o motivo na aba Avaliação', () => {
  it('leva o player da bancada ao ponto dele', async () => {
    const irPara = vi.fn();
    const qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
    qc.setQueryData(avaliacaoBrutoKey('c1'), {
      nota: 4,
      veredito: 'coesa',
      parecer: '',
      apontamentos: [{ tipo: 't', rotulo: 'Emenda abrupta', gravidade: 'media', momento: '07:18', descricao: '', live_seg: 7310.3 }],
      removido_seg: 0,
      total_emendas: 1,
      duracao_hms: '00:09:09',
    });
    tela = montarComFoco(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <TooltipProvider>
            <RightTabsPanel
              corteId="c1"
              desvios={[]}
              selectedDesvioIdx={null}
              onSeek={irPara}
              onGerarManual={vi.fn()}
              onGerarTrechosIA={vi.fn()}
              pendingTrechos={{}}
              transcricao={[]}
              currentTime={0}
              onAtualizarTranscricao={vi.fn()}
              transcricaoAtualizando={false}
            />
          </TooltipProvider>
        </ToastProvider>
      </QueryClientProvider>,
    );
    await assentar();
    const botao = (trecho: string) =>
      tela!.documento.body.achar((n) => n.nodeName === 'BUTTON' && n.textContent.includes(trecho))!;
    clicar(botao('Avaliação'));
    await assentar();
    clicar(botao('Emenda abrupta'));
    expect(irPara.mock.calls).toEqual([[7310.3]]);
  });
});
