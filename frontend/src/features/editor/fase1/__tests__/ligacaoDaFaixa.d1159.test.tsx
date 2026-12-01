import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { TooltipProvider } from '@/components/ui/tooltip';
import { TimelinePanel } from '../TimelinePanel';

// D-1159 (achado B1 da auditoria, rodada 2): o FaixaDeQuadros.d1159 prova que janelas
// diferentes caem em entradas diferentes do cache; falta provar QUAL janela o painel
// entrega à tira. Ela tem de seguir a janela GRAVADA da onda (`waveformPeaksSrc`, que só
// muda no onSuccess do salvar), e não a borda da TELA, que muda a cada arrasto antes de
// salvar. Chavear pela tela era o defeito original: o backend lê a borda gravada, o plano
// da janela antiga ficava em cache sob a chave nova e a tira repetia o último quadro.

const PLANO = {
  corte_id: 'c1',
  versao: '0123456789',
  offset_sec: 90,
  duracao_seg: 120,
  quantidade: 60,
  passo_seg: 2,
  largura_quadro: 160,
  altura_quadro: 90,
};

// A janela gravada é 100–190; na tela, o operador já esticou o fim para 260 sem salvar.
const JANELA = '/api/cortes/c1/waveform-peaks?v=100_190_0';

function painel(cliente: QueryClient) {
  return renderToStaticMarkup(
    <QueryClientProvider client={cliente}>
      <TooltipProvider>
        <TimelinePanel
          corteId="c1"
          audioSrc=""
          waveformPeaksSrc={JANELA}
          audioOffsetSec={90}
          inicioSeg={100}
          fimSeg={260}
          desvios={[]}
          currentTime={100}
          playbackRate={1}
          onSeek={vi.fn()}
          onChangeSpeed={vi.fn()}
          onSetInicioAqui={vi.fn()}
          onSetFimAqui={vi.fn()}
          onAlternarVelocidade={vi.fn()}
        />
      </TooltipProvider>
    </QueryClientProvider>,
  );
}

describe('ligação da faixa de quadros no painel da linha do tempo', () => {
  it('a tira acha o plano da janela gravada da onda, mesmo com a borda da tela diferente', () => {
    const cliente = new QueryClient();
    cliente.setQueryData(['faixa-de-quadros', 'c1', JANELA], PLANO);

    const html = painel(cliente);

    expect(html).not.toContain('carregando quadros…');
    expect(html).toContain('/cortes/c1/faixa-de-quadros/0123456789.jpg');
  });
});
