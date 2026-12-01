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

// A versão da janela GRAVADA, a mesma que a onda usa para pedir os picos.
const JANELA = '/api/cortes/c1/waveform-peaks?v=100_190_0';

function faixa(cliente = new QueryClient(), janelaDaOnda = JANELA) {
  return renderToStaticMarkup(
    <QueryClientProvider client={cliente}>
      <FaixaDeQuadros
        corteId="c1"
        janelaDaOnda={janelaDaOnda}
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
    cliente.setQueryData(['faixa-de-quadros', 'c1', JANELA], PLANO);

    const html = faixa(cliente);

    expect(html).not.toContain('carregando quadros…');
    expect(html).toContain('/cortes/c1/faixa-de-quadros/0123456789.jpg');
  });

  it('segue a janela gravada da onda: borda nova salva pede a faixa nova', () => {
    // Achado da auditoria: a chave era a borda da TELA, que muda antes de salvar. O
    // pedido voltava com o plano da janela antiga (o backend lê a borda gravada),
    // ficava em cache para sempre, e salvar não mudava a chave: a tira repetia o
    // último quadro no trecho estendido. Agora a chave é a versão da onda.
    const cliente = new QueryClient();
    cliente.setQueryData(['faixa-de-quadros', 'c1', JANELA], PLANO);

    const depoisDeSalvar = faixa(cliente, '/api/cortes/c1/waveform-peaks?v=100_260_0');

    expect(depoisDeSalvar).toContain('carregando quadros…');
  });
});
