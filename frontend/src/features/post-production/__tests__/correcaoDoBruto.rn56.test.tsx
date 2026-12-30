import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { CorrecaoDoBruto } from '../CorrecaoDoBruto';
import { dizerCorrecao, mostrarCorrecao, type ConferenciaDoBruto } from '../correcaoDoBruto';

// RN-56: a linha da Pós que diz o que o app corrigiu na webcam e se ficou no tempo.

const conferencia = (muda: Partial<ConferenciaDoBruto> = {}): ConferenciaDoBruto => ({
  situacao: 'fora', aplicado_ms: 700, sobra_ms: 300, trecho_seg: 40, trecho_na_live_seg: 1040, visto: false, interrompida: false, ...muda,
});

describe('o que a linha diz', () => {
  it.each([
    ['conferindo', 'Corrigi a webcam em cerca de 0,7 s. Conferindo o bruto…'],
    ['no_tempo', 'Corrigi cerca de 0,7 s, e o bruto ficou no tempo.'],
    ['fora', 'Corrigi cerca de 0,7 s, mas ainda parece cerca de 0,3 s fora.'],
    ['nao_deu', 'Corrigi cerca de 0,7 s. Não deu para conferir: pouca fala com o rosto na tela.'],
  ] as const)('%s', (situacao, texto) => {
    expect(dizerCorrecao(conferencia({ situacao }))).toBe(texto);
  });

  it('se a conferência não terminou, não põe a culpa na fala', () => {
    expect(dizerCorrecao(conferencia({ situacao: 'nao_deu', interrompida: true }))).toBe(
      'Corrigi cerca de 0,7 s. Não deu para conferir: a medição não terminou.',
    );
  });

  it('some quando já cumpriu o papel', () => {
    const mostra = (muda: Partial<ConferenciaDoBruto>, validado: boolean) => mostrarCorrecao(conferencia(muda), validado);
    expect(mostrarCorrecao(null, false)).toBe(false);
    expect([mostra({ situacao: 'no_tempo' }, false), mostra({ situacao: 'no_tempo' }, true)]).toEqual([true, false]);
    for (const situacao of ['fora', 'nao_deu'] as const) {
      expect([mostra({ situacao }, true), mostra({ situacao, visto: true }, false)]).toEqual([true, false]);
    }
    expect(mostra({ situacao: 'conferindo' }, true)).toBe(true);
  });
});

// Os cliques são provados no navegador: `backend/e2e/test_correcao_do_bruto.py`.
describe('a linha na Pós', () => {
  function desenhar(resposta: ConferenciaDoBruto | null, cenas_validadas = 0) {
    const client = new QueryClient();
    client.setQueryData(['correcao-do-bruto', 'c1', undefined], resposta);
    return renderToStaticMarkup(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <CorrecaoDoBruto projetoId="p1" corte={{ id: 'c1', cenas_validadas }} playerRef={{ current: null }} />
        </MemoryRouter>
      </QueryClientProvider>,
    );
  }

  it('acertar à mão abre a fase 1 no mesmo instante, na pergunta do som', () => {
    const html = desenhar(conferencia());
    expect(html).toContain('Tocar um trecho com fala');
    expect(html).toContain('href="/projetos/p1/cortes/c1?fase=1&amp;ponto=1040&amp;pergunta=som"');
  });

  it('sem nada corrigido, a Pós fica como sempre', () => {
    expect(desenhar(null)).toBe('');
    expect(desenhar(conferencia({ situacao: 'no_tempo' }), 1)).toBe('');
  });
});
