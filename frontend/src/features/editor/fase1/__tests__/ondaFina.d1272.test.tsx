import { readFileSync } from 'node:fs';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { TooltipProvider } from '@/components/ui/tooltip';
import type { Desvio } from '@/types/models';
import { TimelinePanel } from '../TimelinePanel';
import { CONTORNO_SOB_AGULHA, marcarSobAgulha } from '../agulhaDaOnda';
import { LegendaDaTimeline } from '../LegendaDaTimeline';
import { ESTILO_DO_TRECHO, VEU_DO_TRECHO } from '../origemDaBorda';
import { drawRegions, tirarFioDasAlcas, type RegionsInstance } from '../regioesDaOnda';
import { TiraDeQuadros } from '../TiraDeQuadros';
import type { VistaDaOnda } from '../posicoesDaFaixa';

// D-1272: a onda do editor com o limite lido no pixel. A borda dos trechos é de 1 px (e as
// alças do wavesurfer perdem o fio preto de 2 px), o véu do que sai é liso, sem hachura, e
// "ajustado por você" segue distinguível da IA por mais que a cor: o friso no topo.

type Estilo = Record<string, string>;
type Alca = { style: Estilo; part: string };

/** Um elemento de região como o do wavesurfer: com as duas alças quando dá para arrastar. */
function elementoDeRegiao(comAlcas: boolean) {
  const alcas: Alca[] = comAlcas
    ? [
        { part: 'region-handle region-handle-left', style: { borderLeft: '2px solid rgba(0, 0, 0, 0.5)', width: '6px' } },
        { part: 'region-handle region-handle-right', style: { borderRight: '2px solid rgba(0, 0, 0, 0.5)', width: '6px' } },
      ]
    : [];
  return {
    style: {} as Estilo,
    attrs: {} as Record<string, string>,
    title: '',
    alcas,
    setAttribute(k: string, v: string) {
      this.attrs[k] = v;
    },
    querySelectorAll(seletor: string) {
      expect(seletor).toBe('[part~="region-handle"]');
      return this.alcas;
    },
  };
}

type Elemento = ReturnType<typeof elementoDeRegiao>;

function regioesFalsas(comAlcas: boolean) {
  const criadas: { id: string; element: Elemento }[] = [];
  const regions = {
    clearRegions: () => undefined,
    addRegion: (r: { id: string; resize?: boolean }) => {
      const criada = { ...r, element: elementoDeRegiao(comAlcas && r.resize === true) };
      criadas.push(criada);
      return criada;
    },
  } as unknown as RegionsInstance;
  return { regions, criadas };
}

const desvio = (inicio: string, fim: string, extra: Partial<Desvio> = {}) =>
  ({ inicio_hms: inicio, fim_hms: fim, categoria: 'silencio', ...extra }) as unknown as Desvio;

const TRECHOS = [
  desvio('00:00:30', '00:00:50', { rodada: 1, borda_da_rodada: [30, 50] }),
  desvio('00:01:00', '00:01:10', { origem: 'manual' }),
];

describe('a borda do trecho tem 1 px (D-1272)', () => {
  it('IA e você têm borda de 1 px; o de dentro, nenhuma', () => {
    expect(ESTILO_DO_TRECHO.ia.border).toBe('1px solid var(--cc-fio-campo)');
    expect(ESTILO_DO_TRECHO.voce.border).toBe('1px solid var(--cc-iris)');
    expect(ESTILO_DO_TRECHO.dentro.border).toBe('none');
  });

  it('você se distingue da IA também pela forma: o friso íris no topo, só no seu', () => {
    expect(ESTILO_DO_TRECHO.voce.boxShadow).toBe('inset 0 2px 0 var(--cc-iris)');
    expect(ESTILO_DO_TRECHO.ia.boxShadow).toBe('none');
    expect(ESTILO_DO_TRECHO.dentro.boxShadow).toBe('none');
  });

  it('o contorno do trecho sob a agulha tem 1 px e cai sobre a borda, recuado 1 px', () => {
    expect(CONTORNO_SOB_AGULHA).toBe('1px solid var(--cc-aviso)');
    const el = { style: { outline: '', outlineOffset: '' }, toggleAttribute: () => true };
    marcarSobAgulha([{ id: 'desvio-0', element: el as never }], 0);
    expect(el.style).toEqual({ outline: CONTORNO_SOB_AGULHA, outlineOffset: '-1px' });
  });

  it('as alças de arrastar perdem o fio preto, mas continuam lá, com a largura de pegar', () => {
    const el = elementoDeRegiao(true);
    tirarFioDasAlcas(el as unknown as HTMLElement);
    expect(el.alcas.map((a) => [a.style.borderLeft, a.style.borderRight, a.style.width])).toEqual([
      ['none', 'none', '6px'],
      ['none', 'none', '6px'],
    ]);
  });

  it('na onda, todo trecho arrastável sai sem o fio das alças e com o estilo da sua origem', () => {
    const { regions, criadas } = regioesFalsas(true);
    drawRegions(regions, 0, 120, TRECHOS, 0, false, [], 'var(--cc-vidro)');
    const trechos = criadas.filter((r) => r.id.startsWith('desvio-'));
    expect(trechos).toHaveLength(2);
    for (const t of trechos) {
      expect(t.element.alcas).toHaveLength(2);
      for (const alca of t.element.alcas) expect([alca.style.borderLeft, alca.style.borderRight]).toEqual(['none', 'none']);
    }
    expect(trechos.map((t) => t.element.style.boxShadow)).toEqual(['none', 'inset 0 2px 0 var(--cc-iris)']);
  });

  it('travado, o trecho segue sem captar o clique (nada muda no que a onda faz)', () => {
    const { regions, criadas } = regioesFalsas(true);
    drawRegions(regions, 0, 120, TRECHOS, 0, true, [], 'var(--cc-vidro)');
    const trechos = criadas.filter((r) => r.id.startsWith('desvio-'));
    expect(trechos.map((t) => t.element.style.pointerEvents)).toEqual(['none', 'none']);
  });
});

describe('o véu do que sai é liso (D-1272)', () => {
  it('uma camada só do --cc-veu, sem hachura', () => {
    expect(VEU_DO_TRECHO).not.toMatch(/repeating/);
    expect(VEU_DO_TRECHO).toContain('var(--cc-veu)');
    // Liso: o gradiente vai da mesma cor para ela mesma (o véu pela metade).
    const camada = 'color-mix(in oklab, var(--cc-veu) 50%, transparent)';
    expect(VEU_DO_TRECHO).toBe(`linear-gradient(${camada}, ${camada})`);
    for (const estilo of Object.values(ESTILO_DO_TRECHO)) expect(estilo.backgroundImage).toBe(VEU_DO_TRECHO);
  });

  it('a legenda descreve o véu sem listra e usa a borda e o friso da onda', () => {
    const html = renderToStaticMarkup(<LegendaDaTimeline corDoCorte="var(--cc-vidro)" />);
    const texto = html
      .split('>')
      .map((parte) => parte.split('<')[0])
      .join('');
    expect(texto).toContain('véu · sai, pela IA');
    expect(texto).not.toContain('listrado');
    expect(html).not.toContain('repeating');
    expect(html).toMatch(/data-legenda="voce".*?--borda:1px solid var\(--cc-iris\);--friso:inset 0 2px 0 var\(--cc-iris\)/);
    expect(html).toContain('[box-shadow:var(--friso)]');
  });

  it('na filmstrip, o mesmo véu liso, o friso e o contorno de aviso de 1 px', () => {
    const VISTA: VistaDaOnda = { rolagem: 0, larguraVisivel: 300, larguraTotal: 2400, duracao: 120 };
    const html = renderToStaticMarkup(
      <TiraDeQuadros
        estado="pronta"
        vista={VISTA}
        audioOffsetSec={90}
        desvios={[desvio('00:01:40', '00:01:50', { origem: 'manual' })]}
        sobAgulha={0}
        onSeek={() => undefined}
      />,
    );
    expect(html).toContain('data-trecho="voce"');
    expect(html).not.toContain('repeating');
    expect(html).toContain('--friso:inset 0 2px 0 var(--cc-iris)');
    expect(html).toContain('outline-1 -outline-offset-1 outline-aviso');
    expect(html).not.toContain('outline-2');
  });
});

describe('o que fica tem cor própria (D-1272, Paulo: opção A)', () => {
  const painel = () =>
    renderToStaticMarkup(
      <TooltipProvider>
        <TimelinePanel
          audioSrc=""
          waveformPeaksSrc=""
          inicioSeg={0}
          fimSeg={60}
          desvios={[]}
          currentTime={0}
          playbackRate={1}
          onSeek={vi.fn()}
          onChangeSpeed={vi.fn()}
        />
      </TooltipProvider>,
    );

  it('a legenda "fica, aceso" mostra a íris suave, a mesma cor do corte na onda', () => {
    const html = painel();
    expect(html).toContain('--fundo:var(--cc-iris-suave)');
    expect(html).not.toContain('--fundo:var(--cc-vidro)');
    expect(html).toContain('aceso');
  });

  it('o token existe nos dois temas: o claro e o escuro pintam o "fica"', () => {
    const css = readFileSync('src/styles/tokens.css', 'utf8');
    const [escuro, claro] = css.split(":root[data-theme='light']");
    expect(escuro).toMatch(/--cc-iris-suave:\s*rgba\(/);
    expect(claro).toMatch(/--cc-iris-suave:\s*rgba\(/);
  });
});
