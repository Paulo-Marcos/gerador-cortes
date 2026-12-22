import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '../../__tests__/domMinimo';
import { montarComFoco } from '../../__tests__/domComFoco';

// A 1024×900 a barra de ferramentas quebra em duas linhas e, com a legenda, tomava o
// painel: a onda ficava com 0 px. Dar só uma altura mínima à onda empurraria a legenda
// para cima da faixa "O bruto vai ter"; por isso o painel inteiro ganha um piso, medido
// pelo que ele mostra, e quem cede é o player.

const h = vi.hoisted(() => ({ paineis: [] as { minSize?: number }[], medir: [] as (() => void)[] }));

vi.mock('react-resizable-panels', () => ({
  Panel: (p: { minSize?: number; children: ReactNode }) => {
    h.paineis.push({ minSize: p.minSize });
    return <div data-panel="">{p.children}</div>;
  },
}));
vi.mock('@/lib/api', async (original) => ({ ...(await original<typeof import('@/lib/api')>()) }));
vi.mock('@/components/ui/tooltip', () => ({ Tooltip: ({ children }: { children: ReactNode }) => children }));

const { PainelComFaixaDoBruto } = await import('../FaixaDoBruto');
const { TimelinePanel } = await import('../TimelinePanel');
const { ALTURA_MINIMA_DA_ONDA_PX, SELETOR_DA_ONDA, pisoDaLinhaDoTempo } = await import('../pisoDaLinhaDoTempo');

const CORTE = { inicio_seg: 0, fim_seg: 100, desvios: [] };

describe('o piso da linha do tempo, na conta', () => {
  it('com a onda sem altura, sobe até caberem os 48 px dela e todo o resto', () => {
    // 1024×900: 617 px para os dois painéis; barra, régua, legenda, margens e faixa somam 224.
    const piso = pisoDaLinhaDoTempo({ paineis: 617, conteudo: 224, onda: 0 }, 15);

    expect((piso / 100) * 617).toBeGreaterThanOrEqual(224 + ALTURA_MINIMA_DA_ONDA_PX);
    expect((piso / 100) * 617).toBeLessThan(224 + ALTURA_MINIMA_DA_ONDA_PX + 1);
  });

  it('não depende do tamanho atual: painel folgado e apertado dão o mesmo piso', () => {
    const apertado = pisoDaLinhaDoTempo({ paineis: 617, conteudo: 272, onda: 48 }, 15);
    const folgado = pisoDaLinhaDoTempo({ paineis: 617, conteudo: 424, onda: 200 }, 15);

    expect(folgado).toBe(apertado);
  });

  it('em janela alta vale o mínimo de antes', () => {
    expect(pisoDaLinhaDoTempo({ paineis: 2400, conteudo: 224, onda: 0 }, 15)).toBe(15);
  });

  it('nunca passa de 70%: o player tem o mínimo dele (30%)', () => {
    expect(pisoDaLinhaDoTempo({ paineis: 250, conteudo: 224, onda: 0 }, 15)).toBe(70);
  });

  it('sem medida ainda, vale o mínimo de antes', () => {
    expect(pisoDaLinhaDoTempo({ paineis: 0, conteudo: 0, onda: 0 }, 15)).toBe(15);
  });
});

describe('o piso da linha do tempo, na tela', () => {
  let limpar: (() => Promise<void>) | null = null;
  const alturas = { paineis: 617, conteudo: 224, onda: 0 };
  const caixa = (altura: () => number) => ({ getBoundingClientRect: () => ({ height: altura() }) });
  /** O grupo: o player com 65%, a alça de 8 px e a linha do tempo com o resto. */
  const filho = (altura: () => number, painel: boolean) => ({ ...caixa(altura), matches: () => painel });
  const grupo = {
    ...caixa(() => alturas.paineis + 8),
    children: [filho(() => alturas.paineis * 0.65, true), filho(() => 8, false), filho(() => alturas.paineis * 0.35, true)],
  };

  beforeEach(() => {
    h.paineis.length = 0;
    h.medir.length = 0;
    Object.assign(alturas, { paineis: 617, conteudo: 224, onda: 0 });
    vi.stubGlobal(
      'ResizeObserver',
      class {
        constructor(medir: () => void) {
          h.medir.push(medir);
        }
        observe() {}
        disconnect() {}
      },
    );
  });

  afterEach(async () => {
    await limpar?.();
    limpar = null;
    vi.unstubAllGlobals();
  });

  async function abrir() {
    const { documento, limpar: desmontar } = montarComFoco(
      <PainelComFaixaDoBruto minSize={15} order={2} corte={CORTE} audioOffsetMs={0}>
        <i />
      </PainelComFaixaDoBruto>,
    );
    limpar = desmontar;
    // O DOM mínimo não mede nem procura: as três caixas vêm daqui.
    const criar = documento.createElement.bind(documento);
    documento.createElement = (tag: string) =>
      Object.assign(criar(tag), {
        ...caixa(() => alturas.conteudo),
        closest: () => grupo,
        querySelector: (seletor: string) => (seletor === SELETOR_DA_ONDA ? caixa(() => alturas.onda) : null),
      });
    await assentar();
    return { documento };
  }

  it('o painel recebe como mínimo o piso medido, sem contar a alça entre os painéis', async () => {
    await abrir();

    expect(h.paineis.at(-1)!.minSize).toBe(pisoDaLinhaDoTempo(alturas, 15));
    expect(h.paineis.at(-1)!.minSize).toBeGreaterThan(40);
  });

  it('a janela mudou de altura: o piso acompanha', async () => {
    await abrir();
    alturas.paineis = 2400;
    h.medir.forEach((medir) => medir());
    await assentar();

    expect(h.paineis.at(-1)!.minSize).toBe(15);
  });

  it('em janela apertada, o conteúdo guarda a altura dele em vez de se espremer', async () => {
    // Sem isto a legenda e a faixa saem do painel e a conta do piso deixa de valer.
    const { documento } = await abrir();
    const conteudo = documento.body.achar((no) => no.getAttribute('data-panel') !== null)!.childNodes[0];

    expect(conteudo.getAttribute('class')!.split(' ')).toEqual(expect.arrayContaining(['h-full', 'min-h-min']));
  });

  it('a área da onda é a que o piso mede, com a mesma altura mínima no estilo', () => {
    const html = renderToStaticMarkup(
      <QueryClientProvider client={new QueryClient()}>
        <TimelinePanel
          audioSrc="a.mp3"
          waveformPeaksSrc="picos"
          inicioSeg={0}
          fimSeg={100}
          desvios={[]}
          currentTime={0}
          playbackRate={1}
          onSeek={() => undefined}
          onChangeSpeed={() => undefined}
        />
      </QueryClientProvider>,
    );
    const atributo = SELETOR_DA_ONDA.slice(1, -1);
    const area = html.match(new RegExp(`<div[^>]*${atributo}[^>]*>`))?.[0] ?? '';

    // `min-h-N` do Tailwind vale N × 4 px.
    expect(Number(area.match(/\bmin-h-(\d+)\b/)?.[1]) * 4).toBe(ALTURA_MINIMA_DA_ONDA_PX);
  });
});
