import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { TooltipProvider } from '@/components/ui/tooltip';
import { WorkbenchPanelsProvider } from '@/components/workbench/WorkbenchPanelsProvider';
import type { Corte } from '@/types/models';
import { criarRelogioDoPlayer } from '../relogioDoPlayer';

// RN-72 · as duas ligações da tela com a troca do bruto: a faixa chega à Pós nos dois
// arranjos dela, e o salvamento de verdade manda em que bruto as regiões foram desenhadas.

const { atualizarCorte } = vi.hoisted(() => ({ atualizarCorte: vi.fn(async (id: string, _patch: unknown) => ({ id })) }));
vi.mock('@/features/editor/api/cortes', () => ({ cortesApi: { atualizarCorte } }));
vi.mock('../useEditorFase2', () => ({
  useEditorFase2: () => ({
    abaDireita: 'cenas',
    setAbaDireita: vi.fn(),
    cenasFora: [],
    fontePresetSelecionado: 'atual',
    fontePresetMutation: { isPending: false, mutate: vi.fn() },
    layoutYoutube: { regioes: [] },
    segmentosDetectados: [],
    popoverSegmento: null,
    offsetSeg: 0,
    timelineDuration: 60,
    duracaoDoCorte: 60,
    remotionEnabled: true,
  }),
}));
vi.mock('../CenasPanel', () => ({ CenasPanel: () => null }));
vi.mock('../YoutubeLayoutPanel', () => ({ YoutubeLayoutPanel: () => null }));

const { EditorFase2 } = await import('../EditorFase2');
const { useAtualizarCorte } = await import('../../useCortes');

beforeEach(() => {
  atualizarCorte.mockClear();
});

describe('a faixa na Pós', () => {
  const pos = (workbench: boolean, aviso: Corte['aviso_das_regioes']) => {
    const corte = { id: 'c1', projeto_id: 'p1', cenas_validadas: 0, aviso_das_regioes: aviso } as unknown as Corte;
    const props = { videoSrc: '', modoLabel: 'Cenas', cenas: [], corte, relogio: criarRelogioDoPlayer(), onSeek: vi.fn(), workbench };
    return renderToStaticMarkup(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { enabled: false } } })}>
        <MemoryRouter>
          <TooltipProvider>
            <WorkbenchPanelsProvider>
              <EditorFase2 {...(props as unknown as Parameters<typeof EditorFase2>[0])} />
            </WorkbenchPanelsProvider>
          </TooltipProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
  };

  it.each([true, false])('mostra o aviso do corte (workbench: %s)', (workbench) => {
    expect(pos(workbench, { sumiram: 1, encolheram: 0, sem_registro: false })).toContain('1 região de layout saiu do vídeo');
    expect(pos(workbench, null)).not.toContain('região de layout saiu');
  });
});

describe('salvar as regiões', () => {
  const salvar = async (patch: object) => {
    const cliente = new QueryClient();
    cliente.setQueryData(['corte', 'c1'], { id: 'c1', arquivo_clip_path: 'a.mkv' });
    let mutar: (patch: never) => Promise<unknown> = async () => undefined;
    function Tela() {
      mutar = useAtualizarCorte('c1').mutateAsync;
      return null;
    }
    renderToStaticMarkup(
      <QueryClientProvider client={cliente}>
        <Tela />
      </QueryClientProvider>,
    );
    await mutar(patch as never);
    return atualizarCorte.mock.lastCall?.[1];
  };

  it('manda o bruto em que foram desenhadas', async () => {
    expect(await salvar({ layout_youtube: { regioes: [] } })).toEqual({
      layout_youtube: { regioes: [], bruto_das_regioes: 'a.mkv' },
    });
  });

  it('o resto do layout vai como veio (RN-10)', async () => {
    expect(await salvar({ layout_youtube: { fundo: 'x' } })).toEqual({ layout_youtube: { fundo: 'x' } });
  });
});
