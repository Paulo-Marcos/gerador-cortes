import { Thumbnail } from '@remotion/player';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { EstiloDasCenasProvider, FrameOffsetContext, SharedCardZoneFrame, renderCenaV2 } from '@video-renderer/public-api';
import { COMPONENTES_PADRAO, estiloDasCenasDe } from '@/shared/palco/palcoLimpo';
import type { CenaRemotion } from '@/types/models';

// D-1345: o que a auditoria do PR #745 achou sem prova — o formato do espaço decide
// sozinho, a escala do canal é descontada, os pisos de largura e o crescimento na zona.

type Retangulo = { x: number; y: number; w: number; h: number };
type Cards = Partial<typeof COMPONENTES_PADRAO.cards> & { largura_do_texto?: number };

const MARCOS = ['1789', '1815', '1848', '1871', '1914'].map((data) => ({ data, titulo: `Marco de ${data}` }));
const FOLGA = 0.92;

function desenhar({ marcos, cards = {}, zona }: { marcos: number; cards?: Cards; zona?: Retangulo }) {
  const naZona = zona ? { layout_card: 'vertical', layout_youtube_modo: 'compartilhada', layout_card_zone: zona } : {};
  const cena = { tipo: 'linha_tempo', inicio: 0, fim: 5, texto: 'O longo século', marcos: MARCOS.slice(0, marcos), ...naZona } as unknown as CenaRemotion;
  const estiloCenas = estiloDasCenasDe({ ...COMPONENTES_PADRAO, estilo: 'limpo', cards: { ...COMPONENTES_PADRAO.cards, ...cards } });
  function Previa() {
    return (
      <EstiloDasCenasProvider valor={estiloCenas}>
        <FrameOffsetContext.Provider value={0}>
          <SharedCardZoneFrame cena={cena}>{renderCenaV2(cena)}</SharedCardZoneFrame>
        </FrameOffsetContext.Provider>
      </EstiloDasCenasProvider>
    );
  }
  const html = renderToStaticMarkup(
    <Thumbnail component={Previa} compositionWidth={1920} compositionHeight={1080} frameToDisplay={45} durationInFrames={150} fps={30} />,
  );
  return {
    colunas: Number(/grid-template-columns:repeat\((\d+), ?minmax\(0, ?1fr\)\)/.exec(html)?.[1]),
    largura: Number(/width:(\d+)px;display:flex;flex-direction:column;gap:24px/.exec(html)?.[1]),
  };
}

describe('linha do tempo na zona larga que deixa o card crescer (D-1345)', () => {
  it.each([
    { w: 1200, h: 700, marcos: 3, cresce: 1.6 },
    { w: 1200, h: 700, marcos: 2, cresce: 2.4 },
    { w: 900, h: 500, marcos: 3, cresce: 1.25 },
  ])('$w x $h com $marcos marcos: deita e sobra zona para a letra crescer', ({ w, h, marcos, cresce }) => {
    const { colunas, largura } = desenhar({ marcos, cards: { ajuste: 'preencher' }, zona: { x: 40, y: 40, w, h } });
    expect(colunas).toBe(marcos);
    expect((w * FOLGA) / largura).toBeGreaterThanOrEqual(cresce);
  });

  it('no tamanho natural o card não cresce, então ocupa a largura da zona', () => {
    const { largura } = desenhar({ marcos: 3, cards: { ajuste: 'natural' }, zona: { x: 40, y: 40, w: 1000, h: 700 } });
    expect(largura).toBe(1000 * FOLGA);
  });

  it('a largura do texto escolhida pelo canal vence o crescimento', () => {
    const { largura } = desenhar({ marcos: 3, cards: { ajuste: 'preencher', largura_do_texto: 900 }, zona: { x: 40, y: 40, w: 1200, h: 700 } });
    expect(largura).toBe(900);
  });

  it('a escala do canal é do vídeo cheio e não entra na zona', () => {
    const zona = { x: 40, y: 100, w: 400, h: 860 };
    expect(desenhar({ marcos: 3, cards: { escala: 2 }, zona })).toEqual(desenhar({ marcos: 3, zona }));
  });
});

describe('o formato do espaço e os limites da largura (D-1345)', () => {
  it('num espaço em pé fica em pé mesmo quando os marcos caberiam lado a lado', () => {
    expect(desenhar({ marcos: 2, zona: { x: 40, y: 100, w: 560, h: 860 } }).colunas).toBe(1);
  });

  it('no tamanho natural a largura também desconta a escala do canal', () => {
    const caixa = { x: 38, y: 225, w: 395, h: 732 };
    const { largura } = desenhar({ marcos: 3, cards: { ajuste: 'natural', escala: 1.2, zona_no_cheio: caixa } });
    expect(largura).toBe(Math.round((caixa.w * FOLGA) / 1.2));
  });

  it('numa caixa minúscula a largura para em 240, sem quebrar a cada palavra', () => {
    expect(desenhar({ marcos: 3, cards: { zona_no_cheio: { x: 0, y: 0, w: 80, h: 300 } } }).largura).toBe(240);
  });

  it('deitada e apertada, cada marco mantém 200 px e quem encolhe é o card', () => {
    const { largura } = desenhar({ marcos: 5, cards: { zona_no_cheio: { x: 40, y: 800, w: 900, h: 220 } } });
    expect(largura).toBe(5 * 200 + 4 * 24);
  });
});
