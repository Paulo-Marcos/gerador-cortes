import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeAll, describe, expect, it } from 'vitest';
import type { CenaRemotion } from '@/types/models';
import { CenaPlayerPanel } from '../CenaPlayerPanel';
import { criarRelogioDoPlayer } from '../relogioDoPlayer';

// D-1273: a prévia da Pós mostrava só o canto de cima do quadro. O Player do
// Remotion só se ajusta à caixa pelo `style` (largura e altura); com o tamanho
// numa classe, ele escreve 1920x1080 em linha, desenha o vídeo em escala 1 e a
// caixa (overflow hidden) corta o resto. Aqui se lê o tamanho que o Player
// pede para a raiz dele — o mesmo `style` que o navegador obedece.

const CENAS = [
  { tipo: 'barra_inferior', inicio: 0, fim: 8, texto: 'Apresentador de teste' },
] as unknown as CenaRemotion[];

function desenharAPrevia(): string {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <CenaPlayerPanel
        src=""
        cenas={CENAS}
        durationSeg={60}
        relogio={criarRelogioDoPlayer()}
        modoLabel="Cenas"
        onAbrirStudio={() => undefined}
        abrindoStudio={false}
      />
    </QueryClientProvider>,
  );
}

/** O tamanho em linha da raiz do Player (a primeira caixa `position:relative` com overflow). */
function tamanhoDaRaizDoPlayer(html: string): { largura: string; altura: string } {
  const achado = html.match(/style="position:relative;overflow:hidden;width:([^;"]+);height:([^;"]+)/);
  expect(achado, 'a raiz do Player não apareceu no HTML').not.toBeNull();
  return { largura: achado![1], altura: achado![2] };
}

// A primeira renderização do Player custa segundos com a suíte inteira em
// paralelo: ela roda uma vez aqui, com prazo próprio, e não no prazo de cada `it`.
let html = '';
beforeAll(() => {
  html = desenharAPrevia();
}, 30_000);

describe('prévia da Pós mostra o quadro inteiro (D-1273)', () => {
  it('a raiz do Player ocupa a caixa da prévia, em vez dos 1920x1080 da composição', () => {
    expect(tamanhoDaRaizDoPlayer(html)).toEqual({ largura: '100%', altura: '100%' });
  });

  // Guarda do outro lado: a correção não pode mexer no quadro, só na caixa.
  it('a composição continua 1920x1080 dentro dela (o Player escala e centraliza, com faixas)', () => {
    expect(html).toMatch(/style="position:absolute;width:1920px;height:1080px;[^"]*" class="__remotion-player"/);
  });
});
