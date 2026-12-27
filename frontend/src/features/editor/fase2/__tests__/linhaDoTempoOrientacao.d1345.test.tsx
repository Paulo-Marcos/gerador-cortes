import { Thumbnail } from '@remotion/player';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { EstiloDasCenasProvider, FrameOffsetContext, SharedCardZoneFrame, renderCenaV2 } from '@video-renderer/public-api';
import { COMPONENTES_PADRAO, estiloDasCenasDe } from '@/shared/palco/palcoLimpo';
import type { CenaRemotion } from '@/types/models';

// D-1345: a linha do tempo olha o formato do espaço antes de se desenhar. Numa
// caixa em pé ela saía deitada, com 1100 px, e encolhia até a letra sumir.

type Retangulo = { x: number; y: number; w: number; h: number };
type Cards = Partial<typeof COMPONENTES_PADRAO.cards> & { largura_do_texto?: number };

const MARCOS = [
  { data: '1789', titulo: 'Bastilha', detalhe: 'queda do antigo regime' },
  { data: '1815', titulo: 'Waterloo', detalhe: 'fim de Napoleão' },
  { data: '1848', titulo: 'Primavera', detalhe: 'dos povos' },
  { data: '1871', titulo: 'Comuna', detalhe: 'de Paris' },
  { data: '1914', titulo: 'Sarajevo', detalhe: 'começa a guerra' },
];

// A caixa em pé de um preset real, ao lado da webcam (a do print da demanda).
const EM_PE = { x: 38, y: 225, w: 395, h: 732 };
const DEITADA = { x: 96, y: 600, w: 1200, h: 380 };
const FOLGA = 0.92;

function desenhar({ marcos = 3, cards = {}, zona }: { marcos?: number; cards?: Cards; zona?: Retangulo }) {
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
  const grade = /grid-template-columns:(?:1fr|repeat\((\d+), ?minmax\(0, ?1fr\)\))/.exec(html);
  const colunas = grade ? Number(grade[1] ?? 1) : NaN;
  const largura = Number(/width:(\d+)px;display:flex;flex-direction:column;gap:24px/.exec(html)?.[1]);
  return { html, colunas, largura };
}

describe('linha do tempo no vídeo cheio com caixa (D-1345)', () => {
  it('numa caixa em pé, os marcos descem um embaixo do outro, na largura da caixa', () => {
    const { html, colunas, largura } = desenhar({ cards: { ajuste: 'preencher', zona_no_cheio: EM_PE } });
    expect(colunas).toBe(1);
    // Cabe na folga da caixa: a letra não encolhe por causa da largura.
    expect(largura).toBeLessThanOrEqual(Math.round(EM_PE.w * FOLGA));
    expect(largura).toBeGreaterThan(300);
    for (const marco of MARCOS.slice(0, 3)) expect(html).toContain(marco.titulo);
  });

  it('no tamanho natural a caixa em pé também manda na largura', () => {
    const { colunas, largura } = desenhar({ cards: { ajuste: 'natural', zona_no_cheio: EM_PE } });
    expect(colunas).toBe(1);
    expect(largura).toBeLessThanOrEqual(Math.round(EM_PE.w * FOLGA));
  });

  it('a largura do texto do canal não passa da caixa em pé', () => {
    const { largura } = desenhar({ cards: { ajuste: 'preencher', zona_no_cheio: EM_PE, largura_do_texto: 1100 } });
    expect(largura).toBeLessThanOrEqual(Math.round(EM_PE.w * FOLGA));
  });

  it('com o card ampliado, a largura desconta a escala', () => {
    const { largura } = desenhar({ cards: { ajuste: 'preencher', escala: 1.2, zona_no_cheio: EM_PE } });
    expect(largura * 1.2).toBeLessThanOrEqual(EM_PE.w * FOLGA + 1);
  });

  it('numa caixa deitada em que cabe, continua lado a lado', () => {
    const { colunas, largura } = desenhar({ cards: { ajuste: 'preencher', zona_no_cheio: DEITADA } });
    expect(colunas).toBe(3);
    expect(largura).toBe(Math.round(DEITADA.w * FOLGA));
  });

  it('numa caixa pouco mais larga que alta, muitos marcos ficam em pé e poucos deitam', () => {
    const quaseQuadrada = { x: 40, y: 100, w: 720, h: 700 };
    expect(desenhar({ marcos: 5, cards: { zona_no_cheio: quaseQuadrada } }).colunas).toBe(1);
    expect(desenhar({ marcos: 2, cards: { zona_no_cheio: quaseQuadrada } }).colunas).toBe(2);
  });

  it('numa faixa baixa, deita mesmo apertada: em pé a letra ficaria menor', () => {
    expect(desenhar({ marcos: 5, cards: { zona_no_cheio: { x: 40, y: 800, w: 900, h: 220 } } }).colunas).toBe(5);
  });

  it('sem caixa, na tela inteira, continua lado a lado em 1100 px', () => {
    const { colunas, largura } = desenhar({ marcos: 5 });
    expect(colunas).toBe(5);
    expect(largura).toBe(1100);
  });
});

describe('linha do tempo na zona da compartilhada (D-1345)', () => {
  it('numa zona em pé, fica em pé na coluna de 440', () => {
    const { colunas, largura } = desenhar({ zona: { x: 40, y: 100, w: 560, h: 860 } });
    expect(colunas).toBe(1);
    expect(largura).toBe(440);
  });

  it('numa zona larga e baixa, deita', () => {
    expect(desenhar({ zona: { x: 40, y: 40, w: 1299, h: 222 } }).colunas).toBe(3);
  });
});
