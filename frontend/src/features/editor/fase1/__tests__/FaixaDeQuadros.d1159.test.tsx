import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it } from 'vitest';
import { FaixaDeQuadros } from '../FaixaDeQuadros';

// D-1159: o contêiner da filmstrip — busca o plano e entrega à tira o estado certo.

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

function faixa(cliente = new QueryClient()) {
  return renderToStaticMarkup(
    <QueryClientProvider client={cliente}>
      <FaixaDeQuadros
        corteId="c1"
        inicioSeg={100}
        fimSeg={190}
        audioOffsetSec={90}
        desvios={[]}
        currentTime={100}
        ondaRef={{ current: null }}
        ondaPronta={false}
        onSeek={() => undefined}
      />
    </QueryClientProvider>,
  );
}

describe('FaixaDeQuadros', () => {
  it('enquanto o plano não vem, a tira diz que está carregando', () => {
    expect(faixa()).toContain('carregando quadros…');
  });

  it('com o plano, a tira aponta para o sprite da versão dele', () => {
    const cliente = new QueryClient();
    cliente.setQueryData(['faixa-de-quadros', 'c1', 100, 190], PLANO);

    const html = faixa(cliente);

    expect(html).not.toContain('carregando quadros…');
    expect(html).toContain('/cortes/c1/faixa-de-quadros/0123456789.jpg');
  });
});
