import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { TooltipProvider } from '@/components/ui/tooltip';
import { WorkbenchPanelsProvider } from '@/components/workbench/WorkbenchPanelsProvider';
import type { CenaRemotion, Corte } from '@/types/models';
import type { YoutubeLayout } from '@/shared/palco/youtubeLayout';
import { CenaPlayerPanel } from '../CenaPlayerPanel';
import { criarRelogioDoPlayer } from '../relogioDoPlayer';
import { SceneTimeline } from '../SceneTimeline';
import { selecionaNoClique } from '../PistasDaLinhaDoTempo';
import { LINHA_DO_TEMPO_RECOLHIDA_KEY, lerRecolhida, proximaRecolhida } from '../linhaDoTempoRecolhida';
import { aoClicarNaTira } from '../TiraDasTrocas';
import { LegendaDaLinha } from '../CabecalhoDaLinhaDoTempo';

// D-1274: com o vídeo inteiro (D-1273), a prévia da Pós encolhia para ~249x140 em 1280x720,
// porque a linha do tempo (três pistas) e a barra do seletor disputavam a altura. Pedido do
// Paulo: prévia com a altura dela e a coluna rolando; linha do tempo recolhível; Layout baixo;
// Cenas e Áudio numa faixa só (clique leva a agulha, Ctrl+clique seleciona); o seletor e o
// "Abrir no Remotion Studio" na barra de cima da prévia.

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
vi.mock('../AlertaCenasForaDoCorte', () => ({ AlertaCenasForaDoCorte: () => null }));

const { EditorFase2 } = await import('../EditorFase2');

const CENAS = [{ tipo: 'tela_cheia', inicio: 0, fim: 10, texto: 'Cena de teste' } as CenaRemotion];
const LAYOUT: YoutubeLayout = {
  modo_padrao: 'full',
  fundo: 'hud-forte',
  placa: { nome: 'X', papel: 'Y' },
  regioes: [{ inicio: 0, fim: 10, modo: 'compartilhada' }],
  compartilhada: {
    telas: 2,
    crop_facecam: { x: 24, y: 410, w: 340, h: 260 },
    crop_tela: { x: 365, y: 180, w: 1325, h: 720 },
    slot_facecam: { x: 54, y: 405, w: 340, h: 260 },
    slot_tela: { x: 500, y: 150, w: 1325, h: 720 },
  },
  full: { crop: { x: 0, y: 0, w: 1920, h: 1080 }, slot: { x: 0, y: 0, w: 1920, h: 1080 } },
};

const cliente = () => new QueryClient({ defaultOptions: { queries: { enabled: false } } });

function previa(): string {
  return renderToStaticMarkup(
    <QueryClientProvider client={cliente()}>
      <CenaPlayerPanel
        src=""
        cenas={CENAS}
        durationSeg={60}
        relogio={criarRelogioDoPlayer()}
        modoLabel="Cenas"
        onAbrirStudio={() => undefined}
        abrindoStudio={false}
        onToggleRemotion={() => undefined}
      />
    </QueryClientProvider>,
  );
}

function linha(
  extra: { readOnly?: boolean; seekable?: boolean; selectedRegionIdx?: number; waveformCorteId?: string } = {},
): string {
  return renderToStaticMarkup(
    <QueryClientProvider client={cliente()}>
      <TooltipProvider>
        <SceneTimeline
          cenas={CENAS}
          currentTime={5}
          duration={60}
          layoutYoutube={LAYOUT}
          onSeek={vi.fn()}
          onAddRegion={vi.fn()}
          onRegionResize={vi.fn()}
          waveformCorteId="c1"
          {...extra}
        />
      </TooltipProvider>
    </QueryClientProvider>,
  );
}

/** A tag de abertura do elemento com o `data-testid`. */
const tag = (html: string, id: string) => new RegExp(`<[a-z]+[^>]*data-testid="${id}"[^>]*>`).exec(html)?.[0] ?? '';

function comLinhaRecolhida(valor: string | null) {
  vi.stubGlobal('window', {
    localStorage: {
      getItem: (chave: string) => (chave === LINHA_DO_TEMPO_RECOLHIDA_KEY ? valor : null),
      setItem: () => undefined,
    },
  });
}

afterEach(() => vi.unstubAllGlobals());

describe('D-1274 · 1. a prévia ganha a altura dela e a coluna rola', () => {
  it('a caixa do vídeo é 16:9 na largura da coluna, sem disputar a altura (flex-1 saiu)', () => {
    const caixa = tag(previa(), 'caixa-da-previa');
    expect(caixa).toMatch(/aspect-video/);
    expect(caixa).toMatch(/w-full/);
    expect(caixa).toMatch(/flex-none/);
    expect(caixa).not.toMatch(/flex-1|min-h-0/);
  });

  it('na Pós, a coluna da prévia rola e a linha do tempo vem abaixo do vídeo', () => {
    const corte = { id: 'c1', projeto_id: 'p1', cenas_validadas: 0 } as unknown as Corte;
    const html = renderToStaticMarkup(
      <QueryClientProvider client={cliente()}>
        <MemoryRouter>
          <WorkbenchPanelsProvider>
            <TooltipProvider>
              <EditorFase2
                videoSrc=""
                modoLabel="Cenas"
                corte={corte}
                cenas={CENAS}
                playerRef={{ current: null }}
                relogio={criarRelogioDoPlayer()}
                onSeek={vi.fn()}
                onCenasChange={vi.fn()}
                onAbrirStudio={vi.fn()}
                abrindoStudio={false}
              />
            </TooltipProvider>
          </WorkbenchPanelsProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(tag(html, 'coluna-da-previa')).toMatch(/overflow-y-auto/);
    expect(html.indexOf('data-testid="caixa-da-previa"')).toBeLessThan(html.indexOf('data-testid="pista-cenas"'));
  });
});

describe('D-1274 · 2. a linha do tempo recolhe e expande, e a escolha fica lembrada', () => {
  it('aberta: o botão diz que recolhe e aponta para o corpo das pistas', () => {
    const html = linha();
    const botao = /<button[^>]*aria-label="Recolher a linha do tempo"[^>]*>/.exec(html)?.[0] ?? '';
    expect(botao).toContain('aria-expanded="true"');
    const corpo = /aria-controls="([^"]+)"/.exec(botao)?.[1];
    expect(corpo).toBeTruthy();
    expect(html).toContain(`id="${corpo}"`);
  });

  it('recolhida (lida do localStorage): as pistas e o zoom saem; o cabeçalho e as ferramentas de região ficam', () => {
    comLinhaRecolhida('1');
    const html = linha({ selectedRegionIdx: 0 });
    expect(html).toMatch(/<button[^>]*aria-label="Mostrar a linha do tempo"[^>]*aria-expanded="false"|aria-expanded="false"[^>]*aria-label="Mostrar a linha do tempo"/);
    expect(html).not.toContain('data-testid="pista-cenas"');
    expect(html).not.toContain('data-testid="pista-layout"');
    expect(html).not.toContain('Aumentar zoom');
    expect(html).toContain('Linha do tempo');
    expect(html).toContain('Comp.');
    expect(html).toContain('Ajustar início da região travada');
  });

  it('a chave guarda "1" para recolhida; qualquer outra coisa é aberta', () => {
    expect(lerRecolhida('1')).toBe(true);
    expect(lerRecolhida('0')).toBe(false);
    expect(lerRecolhida(null)).toBe(false);
  });

  it('a Revisão final (só leitura) não ganha o recolher, e ignora a escolha da Pós', () => {
    comLinhaRecolhida('1');
    const html = linha({ readOnly: true, seekable: true });
    expect(html).not.toMatch(/a linha do tempo"/);
    expect(html).toContain('data-testid="pista-cenas"');
  });
});

describe('D-1274 · P1 (Paulo: "Cabeçalho + tira fina"): recolhida, fica uma tira com as trocas de cena', () => {
  it('recolhida: sob o cabeçalho, uma tira de poucos pixels com um trecho por cena e a agulha', () => {
    comLinhaRecolhida('1');
    const html = linha();
    expect(tag(html, 'tira-das-trocas')).toMatch(/\bh-1\.5\b/);
    expect(html.match(/data-testid="troca-de-cena"/g)).toHaveLength(CENAS.length);
    expect(tag(html, 'agulha-da-tira')).toContain('--x:8.333');
    expect(html.indexOf('Linha do tempo')).toBeLessThan(html.indexOf('data-testid="tira-das-trocas"'));
  });

  it('na Pós, a tira pinta cada trecho pela origem, como o bloco da pista (recolher não troca as cores)', () => {
    comLinhaRecolhida('1');
    // Sem avisos, a cena da IA é "conferida": a mesma cor (`--cc-info`) do bloco aberto.
    expect(tag(linha(), 'troca-de-cena')).toContain('--cor:var(--cc-info)');
  });

  it('aberta, a tira não aparece (as pistas já mostram as cenas)', () => {
    expect(linha()).not.toContain('data-testid="tira-das-trocas"');
  });
});

describe('D-1274 · 3. a faixa de Layout fica baixa: só marca onde o palco muda', () => {
  it('a pista de Layout tem 16 px (era 44) e continua com a região e as alças', () => {
    const html = linha();
    const pista = tag(html, 'pista-layout');
    expect(pista).toMatch(/\bh-4\b/);
    expect(pista).not.toMatch(/\bh-11\b/);
    expect(html).toContain('aria-label="Região compartilhada"');
    expect(html).toContain('cursor-ew-resize');
  });
});

describe('D-1274 · 4. Cenas e Áudio numa faixa só', () => {
  it('a onda do áudio mora dentro da pista de Cenas e a pista de Áudio sumiu', () => {
    const html = linha();
    const cenas = html.indexOf('data-testid="pista-cenas"');
    const onda = html.indexOf('data-testid="onda-do-audio"');
    const layout = html.indexOf('data-testid="pista-layout"');
    expect(cenas).toBeGreaterThan(0);
    expect(onda).toBeGreaterThan(cenas);
    expect(onda).toBeLessThan(layout);
    expect(html).not.toContain('data-testid="pista-audio"');
    expect(html).not.toContain('>Áudio');
  });

  it('a onda não pega o clique (o fundo da pista leva a agulha) e fica atrás dos blocos', () => {
    const onda = tag(linha(), 'onda-do-audio');
    expect(onda).toContain('pointer-events-none');
    expect(onda).toContain('aria-hidden');
    expect(onda).toContain('items-end');
  });

  it('clique simples só leva a agulha; Ctrl+clique (ou Cmd) seleciona, e só na edição', () => {
    expect(selecionaNoClique({ ctrlKey: false, metaKey: false }, false)).toBe(false);
    expect(selecionaNoClique({ ctrlKey: true, metaKey: false }, false)).toBe(true);
    expect(selecionaNoClique({ ctrlKey: false, metaKey: true }, false)).toBe(true);
    expect(selecionaNoClique({ ctrlKey: true, metaKey: false }, true)).toBe(false);
  });

  it('o bloco de cena segue um botão com foco e estado de selecionado', () => {
    const bloco = /<button[^>]*aria-label="Cena [^"]*"[^>]*>/.exec(linha())?.[0] ?? '';
    expect(bloco).toContain('aria-pressed="false"');
    expect(bloco).toMatch(/focus-visible:/);
  });
});

describe('D-1274 · 5. o seletor e o Remotion Studio sobem para a barra de cima da prévia', () => {
  it('a barra de cima tem Prévia, o seletor, o tempo e o Abrir no Remotion Studio', () => {
    const html = previa();
    const inicio = html.indexOf('data-testid="barra-da-previa"');
    const caixa = html.indexOf('data-testid="caixa-da-previa"');
    const naBarra = html.slice(inicio, caixa);
    expect(naBarra).toContain('Prévia');
    expect(naBarra).toContain('aria-label="O que a prévia mostra"');
    expect(naBarra).toContain('Com cenas');
    expect(naBarra).toContain('Só o vídeo');
    expect(naBarra).toContain('t=');
    expect(naBarra).toContain('Abrir no Remotion Studio');
  });

  it('embaixo do vídeo não sobra barra', () => {
    const html = previa();
    const depoisDaCaixa = html.slice(html.indexOf('data-testid="caixa-da-previa"'));
    expect(depoisDaCaixa).not.toContain('Abrir no Remotion Studio');
    expect(depoisDaCaixa).not.toContain('O que a prévia mostra');
    expect(depoisDaCaixa).not.toContain('border-t');
  });
});

describe('D-1274 · 6. nada some do que a linha do tempo da Pós faz', () => {
  it('aberta, com região travada: Comp., Full, [ ], ] e o zoom continuam', () => {
    const html = linha({ selectedRegionIdx: 0 });
    for (const texto of ['Comp.', 'Full', 'Ajustar início da região travada', 'Ajustar fim da região travada', 'Diminuir zoom', 'Aumentar zoom']) {
      expect(html).toContain(texto);
    }
    expect(html).toContain('data-testid="agulha-da-pos"');
  });
});

describe('D-1274 · P2 (Paulo: "Num popover"): a legenda das origens sai de entre as faixas', () => {
  const botaoDaLegenda = /<button[^>]*aria-haspopup="dialog"[^>]*>Legenda/;

  it('na Pós, o cabeçalho traz o botão "Legenda" e a legenda não fica entre as pistas', () => {
    const html = linha();
    const cabecalho = html.slice(html.indexOf('<header'), html.indexOf('</header>'));
    expect(cabecalho).toMatch(botaoDaLegenda);
    expect(html).not.toContain('pede conferência');
  });

  it('recolhida, o botão continua: a tira também é pintada pela origem', () => {
    comLinhaRecolhida('1');
    expect(linha()).toMatch(botaoDaLegenda);
  });

  it('sem corte (a Revisão final) não há origem, nem botão', () => {
    expect(linha({ readOnly: true, waveformCorteId: undefined })).not.toMatch(/>Legenda/);
  });

  it('aberto, o popover traz as quatro origens', () => {
    const html = renderToStaticMarkup(<LegendaDaLinha defaultOpen portal={false} />);
    expect(html).toMatch(/role="dialog"[^>]*aria-label="Legenda das origens"|aria-label="Legenda das origens"[^>]*role="dialog"/);
    for (const texto of ['da IA, conferida', 'pede conferência', 'manual, a IA não mexe']) expect(html).toContain(texto);
  });
});

describe('D-1274 · o cabeçalho da linha do tempo cabe numa linha em 1280×720', () => {
  // Medido na coluna de 629 px: 605 úteis contra 633 de itens com vão de 12 px; o zoom caía
  // sozinho para a segunda linha. Vão de 8 px e o "Legenda" sem seta somam ~581.
  const cabecalho = (html: string) => html.slice(html.indexOf('<header'), html.indexOf('</header>'));

  it('vão de 8 px e o botão "Legenda" só com o texto', () => {
    const html = cabecalho(linha());
    expect(html).toMatch(/^<header[^>]*\bgap-x-2\b/);
    expect(html).toMatch(/aria-haspopup="dialog"[^>]*>Legenda<\/button>/);
  });

  it('as ferramentas são um grupo à direita: se a coluna estreitar, quebram juntas', () => {
    const grupo = tag(linha(), 'ferramentas-da-linha');
    expect(grupo).toMatch(/\bml-auto\b/);
    expect(grupo).toMatch(/\bflex\b/);
    const html = linha();
    const dentro = html.slice(html.indexOf('data-testid="ferramentas-da-linha"'), html.indexOf('</header>'));
    for (const rotulo of ['Comp.', 'Full', 'aria-label="Diminuir zoom"', 'aria-label="Aumentar zoom"']) expect(dentro).toContain(rotulo);
  });
});

describe('D-1274 · auditoria 1: recolher grava a escolha e a tira leva a agulha', () => {
  it('alternar inverte o estado e guarda a escolha nova ("1" recolhida, "0" aberta)', () => {
    const guardar = vi.fn();
    expect(proximaRecolhida(false, guardar)).toBe(true);
    expect(guardar).toHaveBeenLastCalledWith('1');
    expect(proximaRecolhida(true, guardar)).toBe(false);
    expect(guardar).toHaveBeenLastCalledWith('0');
    expect(guardar).toHaveBeenCalledTimes(2);
  });

  it('sem localStorage, alterna mesmo assim (vale só nesta visita)', () => {
    const quebrado = () => {
      throw new Error('sem localStorage');
    };
    expect(proximaRecolhida(false, quebrado)).toBe(true);
  });

  it('o clique na tira leva a agulha ao segundo do ponto clicado', () => {
    const onSeek = vi.fn();
    const caixa = { left: 100, width: 400 } as DOMRect;
    const evento = (clientX: number) => ({ clientX, currentTarget: { getBoundingClientRect: () => caixa } });
    aoClicarNaTira(onSeek, 60)(evento(300));
    expect(onSeek).toHaveBeenLastCalledWith(30);
    aoClicarNaTira(onSeek, 60)(evento(900));
    expect(onSeek).toHaveBeenLastCalledWith(60);
  });

  it('recolhida, o botão não aponta para um corpo que saiu da página; aberta, aponta para o corpo', () => {
    comLinhaRecolhida('1');
    const recolhida = linha();
    expect(tag(recolhida, 'tira-das-trocas')).not.toBe('');
    expect(recolhida).not.toContain('aria-controls=');
    vi.unstubAllGlobals();
    const aberta = linha();
    const alvo = new RegExp('aria-controls="([^"]+)"').exec(aberta)?.[1];
    expect(alvo).toBeTruthy();
    expect(aberta).toContain(`id="${alvo}"`);
  });
});
