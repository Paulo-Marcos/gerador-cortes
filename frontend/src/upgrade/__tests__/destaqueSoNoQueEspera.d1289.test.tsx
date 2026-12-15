// D-1289: a regra que dá sentido às cores. O destaque aparece só no que espera pelo operador; onde
// ele está, o que está marcado e os instrumentos de precisão são neutros.
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { Selo } from '@/components/ui/selo';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { AgulhaDaPos } from '@/features/editor/fase2/agulhaDaPos';
import { CartaoDaNovidade } from '@/features/novidades/CartaoDaNovidade';
import { esperaVoce } from '@/features/projeto-detalhe/leituraDoMapa';
import { casaEsperaVoce } from '@/features/projetos/regrasDaBiblioteca';
import { projeto } from '@/features/projetos/__tests__/fixtures/projetoDaSala';
import { corDaOnda } from '@/features/shorts/corDaOnda';
import { aplicarTema, migrarPreferencia, resolverTema } from '@/lib/tema';
import { ScreenHeader } from '../ScreenHeader';

const DESTAQUE = /\b(?:text-aviso|bg-feixe|data-tom="convite")/;

describe('quem espera por você', () => {
  it('o corte: o proposto pede ok, o aprovado pede validar cenas, o pronto pede publicar', () => {
    expect(esperaVoce('proposto')).toBe(true);
    expect(esperaVoce('aprovado', 'validar cenas')).toBe(true);
    expect(esperaVoce('pronto')).toBe(true);
  });

  it('o corte com que o app ainda trabalha, o publicado e o riscado não esperam', () => {
    expect(esperaVoce('aprovado', 'gerar cenas')).toBe(false);
    expect(esperaVoce('aprovado')).toBe(false);
    expect(esperaVoce('publicado')).toBe(false);
  });

  it('a casa: espera com corte por aprovar ou live pronta; com tudo a caminho, no ar ou sem lista, não', () => {
    expect(casaEsperaVoce([projeto({ total_cortes: 4 })])).toBe(true);
    expect(casaEsperaVoce([projeto({ total_cortes: 2, total_aprovados: 2, total_video_pronto: 2, total_com_meta: 2 })])).toBe(true);
    expect(casaEsperaVoce([projeto({ status: 'baixando' })])).toBe(false);
    expect(casaEsperaVoce([projeto({ total_cortes: 1, total_publicados: 1 })])).toBe(false);
    expect(casaEsperaVoce([])).toBe(false);
    expect(casaEsperaVoce(undefined)).toBe(false);
  });
});

describe('o destaque na tela', () => {
  it('a segunda linha do cabeçalho só acende quando espera', () => {
    const sub = (espera: boolean) =>
      renderToStaticMarkup(<ScreenHeader titulo="Boa noite, Paulo." sub="4 cortes esperam o seu ok." subEspera={espera} />);
    expect(sub(true)).toMatch(/class="[^"]*text-aviso[^"]*">4 cortes esperam/);
    expect(sub(false)).not.toMatch(DESTAQUE);
  });

  it('a ação da linha leva o destaque e o sublinhado só quando espera', () => {
    const parada = renderToStaticMarkup(<LinkDeAcao espera>Aprovar</LinkDeAcao>);
    expect(parada).toContain('text-aviso');
    expect(parada).toContain('underline');
    const comum = renderToStaticMarkup(<LinkDeAcao>Editar</LinkDeAcao>);
    expect(comum).not.toMatch(DESTAQUE);
    expect(comum).not.toContain('espera=');
  });

  it('a novidade é notícia: nem destaque, nem o giro do que está em curso', () => {
    const cartao = renderToStaticMarkup(
      <CartaoDaNovidade
        nova
        traduzindo={false}
        novidade={{ chave: 'a', categoria: 'changed', titulo_original: 'X.', texto_original: 'X.', demandas: [], traducao: null, nova: true }}
      />,
    );
    expect(cartao).toContain('novo para você');
    expect(cartao).not.toMatch(/data-tom="(?:convite|curso)"/);
  });
});

describe('onde você está é neutro', () => {
  it('o traço da aba ativa', () => {
    const abas = renderToStaticMarkup(
      <Tabs value="a">
        <TabsList>
          <TabsTrigger value="a">A</TabsTrigger>
        </TabsList>
      </Tabs>,
    );
    expect(abas).toContain('after:bg-iris');
    expect(abas).not.toContain('feixe');
  });

  it('a agulha da Pós: traço e rótulo na tinta do foco, sem brilho', () => {
    const agulha = renderToStaticMarkup(<AgulhaDaPos fracao={0.5} tempoSeg={62} arrastando={false} onPointerDown={() => {}} />);
    expect(agulha).toContain('bg-foco');
    expect(agulha).toContain('text-app');
    expect(agulha).not.toMatch(/feixe|shadow-\[0_0/);
  });
});

describe('a etiqueta', () => {
  it('todo selo é uma fita e diz o tom, que escolhe o fundo e o giro no index.css', () => {
    const selo = renderToStaticMarkup(<Selo tom="convite">seu ok</Selo>);
    expect(selo).toMatch(/class="cc-fita /);
    expect(selo).toContain('data-tom="convite"');
  });
});

describe('o Cinza 18% é um tema inteiro', () => {
  it('fica salvo, vale em qualquer sistema e chega ao <html> e à barra', () => {
    expect(migrarPreferencia('cinza')).toBe('cinza');
    expect(resolverTema('cinza', true)).toBe('cinza');
    expect(resolverTema('cinza', false)).toBe('cinza');
    const posto: string[] = [];
    const alvo = { setAttribute: (nome: string, valor: string) => void posto.push(`${nome}=${valor}`) };
    aplicarTema(alvo, alvo, 'cinza', () => '#a6aaaf');
    expect(posto).toEqual(['data-theme=cinza', 'content=#a6aaaf']);
  });
});

describe('a onda do short', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('sai do token da onda, na força pedida', () => {
    vi.stubGlobal('document', { documentElement: {} });
    vi.stubGlobal('getComputedStyle', () => ({ getPropertyValue: (t: string) => (t === '--cc-onda' ? ' #4b3f9c' : '') }));
    expect(corDaOnda(85)).toBe('color-mix(in oklab, #4b3f9c 85%, transparent)');
  });
});
