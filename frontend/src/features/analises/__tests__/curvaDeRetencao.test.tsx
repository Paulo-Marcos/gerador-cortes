import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { CurvaDeRetencao, FrenteAoCanal, LeituraDaCurva } from '../api';

// RN-70: a curva de retenção do vídeo, o normal do canal e as marcas, sem dizer a causa.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  return { curva: vi.fn(), lista: vi.fn(), status: vi.fn() };
});
vi.mock('../api', () => ({
  analisesApi: { curvaDeRetencao: h.curva, frenteAoCanal: h.lista, obterYoutubeStatsStatus: h.status },
}));
// O diálogo do Radix mede a janela, que o DOM mínimo não tem; aqui importa o miolo.
vi.mock('@/components/ui/modal', () => ({
  Modal: ({ children }: { children: ReactNode }) => <div role="dialog">{children}</div>,
}));

import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import {
  falarDaAbertura,
  falarDaFalta,
  falarDaQueda,
  falarDeQuemSegura,
  falarDoNormal,
  falarDoTrecho,
  pontoSob,
  topoDoGrafico,
  tracar,
  trechoDoPonto,
  yDoValor,
} from '../curvaDeRetencao';
import { CurvaDeRetencaoModal } from '../CurvaDeRetencaoModal';
import { FrenteAoCanalSecao } from '../FrenteAoCanalSecao';
import { GraficoDaCurva } from '../GraficoDaCurva';

const leitura = (extra: Partial<LeituraDaCurva> = {}): LeituraDaCurva => ({
  pontos: Array.from({ length: 100 }, (_, i) => 0.9 - i / 200),
  normal: { pontos: Array.from({ length: 100 }, () => 0.5), base: 24, base_desde: '2026-07-03', faltam: 0 },
  abertura: { segundo: 30, ficaram: 0.684, normal: 0.72 },
  quedas: [{ inicio_seg: 240, fim_seg: 258, variacao: -0.08 }],
  seguram: [{ inicio_seg: 300, fim_seg: 360, variacao: -0.004 }],
  ...extra,
});
const curva = (extra: Partial<CurvaDeRetencao> = {}): CurvaDeRetencao => ({
  video_id: 'abc', titulo: 'O corte da semana', tipo: 'corte', duracao_seg: 600, minimo_de_views: 100,
  estado: 'pronta', tenta_de_novo_em: null, leitura: leitura(), ...extra,
});
const texto = (html: string) => [...html.matchAll(/>([^<]+)/g)].map((m) => m[1]).join(' ').replace(/\s+/g, ' ');

let qc: QueryClient;
beforeEach(() => {
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  vi.clearAllMocks();
});
const janela = (dados: CurvaDeRetencao) => {
  qc.setQueryData(['analises', 'frente-ao-canal', 'curva', 'abc'], dados);
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <CurvaDeRetencaoModal video={{ video_id: 'abc', titulo: 'O corte da semana' }} aoFechar={() => {}} />
    </QueryClientProvider>,
  );
};

describe('as frases', () => {
  it('a abertura diz quanto ficou e o normal, quando há', () => {
    expect(falarDaAbertura(leitura().abertura)).toBe(
      'Aos 30 segundos, 68% do público seguia assistindo; o normal do canal é 72%.',
    );
    expect(falarDaAbertura({ segundo: 3, ficaram: 0.9, normal: null })).toBe(
      'Aos 3 segundos, 90% do público seguia assistindo.',
    );
  });

  it('as marcas são trechos com o tamanho', () => {
    expect(falarDoTrecho({ inicio_seg: 240, fim_seg: 258 })).toBe('4:00 a 4:18');
    expect(falarDoTrecho({ inicio_seg: 4.1, fim_seg: 4.4 })).toBe('em 0:04');
    expect(falarDaQueda(leitura().quedas[0])).toBe('8 pontos a menos');
    expect(falarDeQuemSegura(leitura().seguram[0])).toBe('quase ninguém saiu');
    expect(falarDeQuemSegura({ inicio_seg: 0, fim_seg: 9, variacao: 0.05 })).toBe('5 pontos a mais');
  });

  it('o normal diz de quantos vídeos veio, ou quantas curvas faltam', () => {
    expect(falarDoNormal(leitura().normal, 'corte')).toBe(
      'O normal é o meio de 24 cortes de duração parecida publicados desde 03/07/26, antes deste.',
    );
    const sem = { pontos: null, base: 13, base_desde: null, faltam: 7 };
    expect(falarDoNormal(sem, 'short')).toBe(
      'Ainda sem o normal do canal: faltam 7 curvas de shorts publicados antes deste.',
    );
    expect(falarDoNormal({ ...sem, faltam: 1 }, 'corte')).toContain('falta 1 curva');
  });

  it('sem curva, cada motivo tem a sua frase', () => {
    expect(falarDaFalta(curva())).toBeNull();
    expect(falarDaFalta(curva({ estado: 'pouco_publico' }))).toContain('menos de 100 views engajadas');
    expect(falarDaFalta(curva({ estado: 'na_fila' }))).toContain('ainda não foi buscada');
    expect(falarDaFalta(curva({ estado: 'falhou', tenta_de_novo_em: '2026-11-02T10:00:00' }))).toContain('02/11/26');
    expect(falarDaFalta(curva({ estado: 'falhou' }))).toContain('parou de tentar');
  });
});

describe('o desenho', () => {
  it('o alto do gráfico cabe quem voltou para rever', () => {
    expect(topoDoGrafico([0.9, 0.2], [])).toBe(1);
    expect(topoDoGrafico([0.9], [1.1])).toBeCloseTo(1.2);
    expect(topoDoGrafico([1.2])).toBeCloseTo(1.2);
  });

  it('100% fica no alto, zero embaixo, e o traço cobre todos os pontos', () => {
    expect([yDoValor(1, 1), yDoValor(0, 1)]).toEqual([0, 260]);
    expect(tracar([1, 0.5], 1)).toBe('M200.0 0.0L600.0 130.0');
  });

  it('a posição do ponteiro acha o ponto e o trecho do vídeo', () => {
    expect([pontoSob(-0.1, 100), pontoSob(0.405, 100), pontoSob(1, 100)]).toEqual([0, 40, 99]);
    expect(trechoDoPonto(40, 100, 600)).toBe('4:00 a 4:06');
  });
});

describe('a janela', () => {
  it('mostra a abertura, as duas linhas, o tempo no eixo e as marcas', () => {
    const html = janela(curva());
    const lido = texto(html);
    expect(lido).toContain('68% do público');
    expect(lido).toContain('Normal do canal');
    for (const tempo of ['0:00', '2:30', '5:00', '7:30', '10:00']) expect(lido).toContain(tempo);
    expect(lido).toContain('4:00 a 4:18 · 8 pontos a menos');
    expect(lido).toContain('5:00 a 6:00 · quase ninguém saiu');
    expect(lido).toContain('não por quê');
    expect(html.match(/<path[^>]+stroke-(info|fg-3)/g)).toHaveLength(2);
  });

  it('sem o normal, desenha só o vídeo e diz quantas curvas faltam', () => {
    const normal = { pontos: null, base: 13, base_desde: null, faltam: 7 };
    const html = janela(curva({ leitura: leitura({ normal }) }));
    expect(html.match(/<path[^>]+stroke-(info|fg-3)/g)).toHaveLength(1);
    expect(texto(html)).toContain('faltam 7 curvas');
    expect(texto(html)).not.toContain('Normal do canal');
  });

  it('sem marca, diz que não houve', () => {
    const lido = texto(janela(curva({ leitura: leitura({ quedas: [], seguram: [] }) })));
    expect(lido).toContain('Nenhuma queda fora do ritmo');
    expect(lido).toContain('Nenhum trecho segurou');
  });

  it('com pouco público não há gráfico, só o motivo', () => {
    const html = janela(curva({ estado: 'pouco_publico', leitura: null }));
    expect(html).not.toContain('role="slider"');
    expect(texto(html)).toContain('menos de 100 views engajadas');
  });
});

type Tela = ReturnType<typeof montarComElementos>;
const um = (tela: Tela, papel: string, valor: string) => {
  const [no] = tela.achar((n) => n.attributes[papel] === valor);
  if (!no) throw new Error(`não achei ${papel}="${valor}"`);
  return no;
};

describe('o uso', () => {
  it('as setas leem a curva ponto a ponto, sem passar das pontas', async () => {
    const tela = montarComElementos(<GraficoDaCurva leitura={leitura()} duracaoSeg={600} />);
    await assentar();
    const cursor = () => um(tela, 'role', 'slider');
    const apertar = (key: string) => tela.disparar(cursor(), 'onKeyDown', { key, preventDefault: () => {} });
    await apertar('ArrowRight');
    expect(cursor().attributes['aria-valuetext']).toBe('0:06 a 0:12: 90% neste vídeo, 50% no normal do canal');
    await apertar('End');
    await apertar('ArrowRight');
    expect(cursor().attributes['aria-valuenow']).toBe('100');
    await tela.limpar();
  });

  it('"Ver a curva" na linha do vídeo abre a curva dele', async () => {
    const comparacao = { valor: 40, mediana: 35, diferenca: 5, base: 20, base_desde: '2026-07-03', faltam: 0 };
    h.status.mockResolvedValue({ total: 1, videos: [], falha: null });
    h.curva.mockResolvedValue(curva({ estado: 'na_fila', leitura: null }));
    h.lista.mockResolvedValue({
      total: 1, medidos: 1, na_fila: 0, em_curso: 0, proximo_fecha_em: null, tipo_pela_duracao: 0,
      videos: [{
        video_id: 'abc', titulo: 'O corte da semana', duracao_seg: 600, publicado_em: '2026-10-01',
        estado: 'medido', tenta_de_novo_em: null, views: comparacao, retencao: comparacao,
      }],
    } satisfies FrenteAoCanal);
    const tela = montarComElementos(
      <QueryClientProvider client={qc}>
        <FrenteAoCanalSecao />
      </QueryClientProvider>,
    );
    await assentar();
    expect(h.curva).not.toHaveBeenCalled();
    await tela.disparar(um(tela, 'aria-label', 'Ver a curva de O corte da semana'), 'onClick');
    await assentar();
    expect(h.curva).toHaveBeenCalledWith('abc');
    await tela.limpar();
  });
});
