import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { CenaRemotion } from '@/types/models';
import { CenaPlayerPanel } from '../CenaPlayerPanel';
import { criarRelogioDoPlayer } from '../relogioDoPlayer';

// D-1273 (P1, escolha do Paulo): com o quadro inteiro na caixa, a barra nativa
// do Remotion (play, volume, tempo, busca, tela cheia) caía POR CIMA do vídeo e,
// em 1280x720, cobria um terço dele. O transporte da Pós mora fora do vídeo
// (DIRECAO §7.4): tocar e pausar ficam no Espaço e no clique sobre o vídeo.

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
        onToggleRemotion={() => undefined}
      />
    </QueryClientProvider>,
  );
}

describe('prévia da Pós sem os controles nativos do Remotion (D-1273, P1)', () => {
  it('não desenha o play, o volume nem a tela cheia por cima do vídeo', () => {
    const html = desenharAPrevia();
    expect(html).not.toContain('Play video');
    expect(html).not.toContain('Mute sound');
    expect(html).not.toContain('Enter Fullscreen');
  });

  it('o transporte de baixo continua: "Com cenas · Só o vídeo" e o Remotion Studio', () => {
    const html = desenharAPrevia();
    expect(html).toContain('Com cenas');
    expect(html).toContain('Só o vídeo');
    expect(html).toContain('Abrir no Remotion Studio');
  });
});
