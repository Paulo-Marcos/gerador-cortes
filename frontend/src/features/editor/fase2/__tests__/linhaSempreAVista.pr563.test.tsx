import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { TooltipProvider } from '@/components/ui/tooltip';
import { entrarNoFoco, storeDoFoco } from '@/upgrade/modoFoco';
import type { CenaRemotion, Corte } from '@/types/models';
import { criarRelogioDoPlayer } from '../relogioDoPlayer';

// Issue 563: o vídeo tinha a altura do quadro na largura da coluna, e em 1920×950 empurrava a linha
// do tempo para baixo da dobra. Agora ela tem lugar cativo e o quadro cabe no que sobra. Medida de
// verdade só no navegador (o Chromium da prova está no PR); aqui se fixam as peças que a sustentam.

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
vi.mock('../CenasPanel', () => ({ CenasPanel: () => <p>painel-de-cenas</p> }));
vi.mock('../YoutubeLayoutPanel', () => ({ YoutubeLayoutPanel: () => null }));

const { EditorFase2 } = await import('../EditorFase2');

function desenhar(cenas: CenaRemotion[] = [{ tipo: 'tela_cheia', inicio: 0, fim: 10 } as CenaRemotion]): string {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { enabled: false } } })}>
      <MemoryRouter>
        <TooltipProvider>
          <EditorFase2
            videoSrc=""
            modoLabel="Cenas"
            corte={{ id: 'c1', projeto_id: 'p1', cenas_validadas: 0 } as unknown as Corte}
            cenas={cenas}
            playerRef={{ current: null }}
            relogio={criarRelogioDoPlayer(12)}
            onSeek={vi.fn()}
            onCenasChange={vi.fn()}
            onAbrirStudio={vi.fn()}
            abrindoStudio={false}
            velocidade={{ taxa: 1.5, alternar: vi.fn() }}
          />
        </TooltipProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const botao = (html: string, rotulo: string) => new RegExp(`<button[^>]*aria-label="${rotulo}[^>]*>`).exec(html)?.[0] ?? '';

let html = '';
beforeAll(() => {
  html = desenhar();
}, 30_000);
afterEach(() => storeDoFoco.zerar());

describe('a linha do tempo fica sempre à vista', () => {
  const dentroDaColuna = () => html.slice(html.indexOf('data-testid="coluna-da-previa"'));

  it('a prévia ocupa o que sobra, com piso, em vez da altura que o quadro pedir', () => {
    expect(dentroDaColuna()).toMatch(/^[^>]*><div class="min-h-60 flex-1">/);
  });

  it('o quadro é o maior 16:9 que cabe nesse espaço: a altura também o limita', () => {
    expect(html).toMatch(/\[container-type:size\]"><div data-testid="caixa-da-previa" class="[^"]*max-w-\[calc\(100cqh\*16\/9\)\]/);
  });

  it('a linha do tempo não encolhe e gruda no pé quando a janela é baixa demais', () => {
    expect(html).toMatch(/<div class="sticky bottom-0 z-20 flex-none"><section/);
  });
});

describe('os controles do player voltaram, fora do vídeo', () => {
  it('tocar, cena anterior e próxima, som, volume, velocidade, tela cheia e modo foco', () => {
    for (const rotulo of ['Tocar \\(Space\\)', 'Cena anterior \\(Shift\\+←\\)', 'Próxima cena \\(Shift\\+→\\)', 'Tirar o som', 'Velocidade 1,5x', 'Só o vídeo em tela cheia', 'Modo foco: player e linha do tempo']) {
      expect(botao(html, rotulo), rotulo).not.toBe('');
    }
    expect(html).toMatch(/<input[^>]*type="range"[^>]*aria-label="Volume"/);
    expect(html).toContain('title="Alternar 1x e a velocidade de trabalho (Ctrl+U)"');
    expect(html).toContain('00:12 / 01:00');
  });

  it('ficam entre o quadro e a linha do tempo, e não por cima do vídeo', () => {
    const [quadro, transporte, linha] = ['caixa-da-previa', 'transporte-da-previa', 'pista-cenas'].map((id) => html.indexOf(`data-testid="${id}"`));
    expect(quadro).toBeGreaterThan(0);
    expect(transporte).toBeGreaterThan(quadro);
    expect(linha).toBeGreaterThan(transporte);
    expect(/data-testid="transporte-da-previa"[^>]*>/.exec(html)![0]).not.toContain('absolute');
  });

  it('sem cenas, anterior e próxima ficam desabilitados', () => {
    const vazio = desenhar([]);
    expect(botao(html, 'Próxima cena')).not.toContain('disabled=""');
    expect(botao(vazio, 'Próxima cena')).toContain('disabled=""');
    expect(botao(vazio, 'Cena anterior')).toContain('disabled=""');
  });
});

describe('no modo foco', () => {
  const painel = (h: string) => /<div class="([^"]*)"[^>]*data-panel-id="editor-fase2-lateral"|data-panel-id="editor-fase2-lateral"[^>]*class="([^"]*)"/.exec(h);

  it('o painel lateral some da vista mas segue montado, com o rascunho não salvo dentro', () => {
    storeDoFoco.aplicar(entrarNoFoco);
    const foco = desenhar();
    expect(painel(foco)?.slice(1).join('')).toContain('hidden');
    expect(foco).toContain('painel-de-cenas');
    expect(foco).toContain('data-testid="caixa-da-previa"');
    expect(foco).toContain('data-testid="pista-cenas"');
    expect(botao(foco, 'Sair do modo foco')).toContain('aria-pressed="true"');
  });

  it('fora dele, o painel está à vista', () => {
    expect(painel(html)?.slice(1).join('') ?? '').not.toContain('hidden');
  });
});
