import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { LegendaPrevia } from '../LegendaPrevia';

// Numa colagem o tempo do bruto não vira tempo do short por subtração: a palavra
// acesa tem de sair do mesmo instante que escolheu a página.
describe('realce da prévia numa colagem', () => {
  it('acende a palavra que está sendo dita no segundo pedaço', () => {
    const html = renderToStaticMarkup(
      <LegendaPrevia
        palavras={[
          { texto: 'primeira', inicio_seg: 1, fim_seg: 1.5 },
          { texto: 'segunda', inicio_seg: 51, fim_seg: 51.5 },
        ]}
        inicioSeg={0}
        fimSeg={60}
        segmentos={[
          { inicio_seg: 0, fim_seg: 10 },
          { inicio_seg: 50, fim_seg: 60 },
        ]}
        tempoAtualSeg={51.2}
        cor="#facc15"
      />,
    );

    expect(html).toMatch(/color:#facc15[^>]*>\s*segunda/);
  });
});
