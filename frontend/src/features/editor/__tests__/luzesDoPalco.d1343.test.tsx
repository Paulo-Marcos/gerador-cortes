import { Thumbnail } from '@remotion/player';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { EstiloDasCenasProvider, FrameOffsetContext, renderCenaV2, type MarcasDoCorte } from '@video-renderer/public-api';
import { PalcoLimpoCompartilhado, type ConfigCompartilhada } from '@/features/editor/fase2/PalcoLimpoCompartilhado';
import type { CenaRemotion } from '@/types/models';
import { marcasDoCorte } from '@/shared/palco/marcasDoCorte';
import { COMPONENTES_PADRAO, FundoLimpo, estiloDasCenasDe, luzesDoCorte, type ComponentesDoPalco } from '@/shared/palco/palcoLimpo';

// D-1343 (RN-75): Fire e Leitura escolhem a cor das luzes do palco limpo e do
// acento, no palco, na placa e nos cards. A prévia monta as peças do renderer,
// então o que se confere aqui é o que o vídeo desenha.

const marcas = (fire = false, leitura = false): MarcasDoCorte => ({ fire, leitura });

const TIPOS: [string, MarcasDoCorte, string, string, string][] = [
  ['normal', marcas(), '46,196,140', '38,132,150', '#45D6A0'],
  ['Fire', marcas(true), '255,84,44', '255,168,38', '#FF7A45'],
  ['Leitura', marcas(false, true), '64,120,255', '88,196,255', '#6FB4FF'],
  ['Fire + Leitura', marcas(true, true), '255,84,44', '64,130,255', '#FF7A45'],
];

const limpo = (doCorte?: MarcasDoCorte): ComponentesDoPalco => ({ ...COMPONENTES_PADRAO, estilo: 'limpo', marcas: doCorte });

const LAYOUT: ConfigCompartilhada = {
  telas: 1,
  crop_facecam: { x: 0, y: 0, w: 400, h: 400 },
  crop_tela: { x: 0, y: 0, w: 1920, h: 1080 },
  slot_facecam: { x: 40, y: 600, w: 400, h: 400 },
  slot_tela: { x: 500, y: 150, w: 1325, h: 745 },
};

const palcoNaPrevia = (doCorte?: MarcasDoCorte) =>
  renderToStaticMarkup(
    <PalcoLimpoCompartilhado
      videoSrc=""
      config={LAYOUT}
      placa={{ nome: 'Fulano', papel: 'Convidado' }}
      palco={limpo(doCorte)}
      midia={() => null}
    />,
  );

function card(cena: Partial<CenaRemotion>, doCorte?: MarcasDoCorte): string {
  const Previa = () => (
    <EstiloDasCenasProvider valor={estiloDasCenasDe(limpo(doCorte))}>
      <FrameOffsetContext.Provider value={0}>
        {renderCenaV2({ inicio: 0, fim: 6, ...cena } as CenaRemotion)}
      </FrameOffsetContext.Provider>
    </EstiloDasCenasProvider>
  );
  return renderToStaticMarkup(
    <Thumbnail component={Previa} compositionWidth={1920} compositionHeight={1080} frameToDisplay={60} durationInFrames={180} fps={30} />,
  );
}

describe('a cor do palco limpo segue o tipo do corte (D-1343)', () => {
  it.each(TIPOS)('%s: as duas luzes e o papel da placa', (_nome, doCorte, embaixo, emCima, acento) => {
    const html = palcoNaPrevia(doCorte);
    expect(html).toContain(`at 0% 100%, rgba(${embaixo},`);
    expect(html).toContain(`at 100% 0%, rgba(${emCima},`);
    expect(html).toContain(`color:${acento}`);
  });

  it('a luz some sem borda: cada passo cai menos que o anterior, até zero', () => {
    const forcas = [...palcoNaPrevia(marcas(true)).matchAll(/rgba\(255,84,44,([\d.]+)\)/g)].map((m) => Number(m[1]));
    const quedas = forcas.slice(1).map((f, i) => forcas[i] - f);
    expect(forcas.at(-1)).toBe(0);
    expect(quedas.every((q, i) => q > 0 && (i === 0 || q < quedas[i - 1]))).toBe(true);
    expect(quedas.at(-1)).toBeLessThan(0.01);
  });

  it('sem marcas (a tela de Canais) vale o normal', () => {
    expect(palcoNaPrevia()).toBe(palcoNaPrevia(marcas()));
    expect(luzesDoCorte(null)).toEqual(luzesDoCorte(marcas()));
  });

  it('o fundo que não tem aurora não muda com o tipo', () => {
    const fundo = (doCorte: MarcasDoCorte) => renderToStaticMarkup(<FundoLimpo fundo="linho" marcas={doCorte} />);
    expect(fundo(marcas(true))).toBe(fundo(marcas()));
  });

  const CARDS: Partial<CenaRemotion>[] = [
    { tipo: 'pergunta_transicao', texto: 'Quem paga a conta?' },
    { tipo: 'citacao_autor', texto: 'Tudo que é sólido', autor: 'Autor' },
    { tipo: 'destaque_numerico', texto: '42%', contexto: 'dos votos' },
    { tipo: 'enfase', texto: 'Juro' },
    { tipo: 'fonte_referencia', fonte: 'Um jornal' },
    { tipo: 'barra_inferior', texto: 'Fulano', subtexto: 'Convidado' },
    { tipo: 'comparativo_contraponto', texto: 'Um lado', subtexto: 'O outro' },
    { tipo: 'lista_enumerada', texto: 'Motivos', itens: [{ titulo: 'Primeiro' }] },
    { tipo: 'linha_tempo', texto: 'Datas', marcos: [{ data: '1917', titulo: 'Outubro' }] },
  ] as Partial<CenaRemotion>[];

  it.each(CARDS)('o card $tipo sai no acento do corte', (cena) => {
    const leitura = card(cena, marcas(false, true));
    expect(leitura).toContain('#6FB4FF');
    expect(leitura).not.toContain('#45D6A0');
    expect(card(cena)).toContain('#45D6A0');
  });

  it('no estilo atual as marcas não viajam', () => {
    expect(estiloDasCenasDe({ ...COMPONENTES_PADRAO, marcas: marcas(true) })).not.toHaveProperty('marcas');
  });

  it('is_leitura vem 0/1 do banco; sem corte não há marcas', () => {
    expect(marcasDoCorte({ is_fire: true, is_leitura: 0 })).toEqual({ fire: true, leitura: false });
    expect(marcasDoCorte(undefined)).toBeUndefined();
  });
});
