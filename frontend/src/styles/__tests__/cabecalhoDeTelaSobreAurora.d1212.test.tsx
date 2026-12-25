// D-1212 (DIRECAO §8.1): o `ScreenHeader` escreve o sobretítulo e o subtítulo direto sobre a
// aurora, sem o painel que a D-1196 pôs nos cabeçalhos de dentro da live. Medido: isso só
// passa porque a capa NUNCA fica atrás dele — a casca só pinta a capa dentro de uma live, e
// lá a linha do topo substitui o cabeçalho. Este teste guarda as duas metades:
//   1. rota a rota, a casca montada nunca junta a aurora da capa com o cabeçalho de tela;
//   2. sobre a aurora sem capa (os halos), o texto pequeno dele passa 4,5:1 nos dois temas.
// Se uma tela passar a ter a capa da live da rota E o cabeçalho, a metade 1 reprova: com
// capa, esse texto sem painel cai para perto de 1:1, e a saída é a da D-1196. A guarda só
// enxerga a capa que ela semeia no cache (a da live 267): capa de outra fonte passa.
//
// Como na D-1196, nada é número copiado: cores saem do `tokens.css`; posição dos halos e
// classes do texto saem do HTML que os componentes desenham.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { Aurora } from '@/components/ui/aurora';
import { consultaDaMiniatura } from '@/hooks/useMiniaturaDaCapa';
import { projetoKey } from '@/shared/chavesDeCache';
import { ScreenHeader } from '@/upgrade/ScreenHeader';
import { UpgradeShell } from '@/upgrade/UpgradeShell';
import { telaDaRota, type TelaId } from '@/upgrade/upgradeRoutes';
import { capaDaLive } from '@/upgrade/useLuzDaSala';

/** Uma URL por tela. O `Record` obriga a tela nova a entrar aqui. */
const ROTA_DE: Record<TelaId, string> = {
  biblioteca: '/projetos',
  projeto: '/projetos/267',
  cortes: '/projetos/267/cortes/7',
  pos: '/projetos/267/post-production?corte=7',
  metadados: '/projetos/267/metadados?corte=7',
  revisao: '/projetos/267/final-review?corte=7',
  shorts: '/shorts',
  fire: '/shorts/7',
  prateleira: '/shorts/7/workspace',
  prontos: '/prontos',
  temas: '/temas',
  lives: '/buscar-lives',
  ranking: '/ranking-lives',
  thumbs: '/padroes-thumbnail',
  analises: '/analises',
  fila: '/fila',
  atalhos: '/atalhos',
  novidades: '/novidades',
  config: '/canais',
  kit: '/upgrade',
  erro: '/rota-que-nao-existe',
};

/** A casca montada na rota, com a live 267 e a miniatura da capa dela já em cache. */
function casca(rota: string) {
  const cache = new QueryClient();
  const live = { youtube_url: 'https://www.youtube.com/watch?v=abcdefghijk' };
  cache.setQueryData(projetoKey('267'), live);
  cache.setQueryData(consultaDaMiniatura(capaDaLive(live)).queryKey, 'blob:capa-clara');
  const html = renderToStaticMarkup(
    <QueryClientProvider client={cache}>
      <MemoryRouter initialEntries={[rota]}>
        <UpgradeShell>
          <div />
        </UpgradeShell>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return {
    comCapa: html.includes('data-aurora="capa"'),
    comCabecalho: /<h1 class="[^"]*text-display/.test(html),
  };
}

/** O 404 de dentro de uma live: a rota tem projeto, a tela não é da live e o cabeçalho
 *  aparece. Ali só o `dentroDeUmaLive` do `useLuzDaSala` mantém a capa apagada. */
const ERRO_NA_LIVE = '/projetos/267/rota-que-nao-existe';

const AMOSTRAS = [...(Object.entries(ROTA_DE) as [TelaId, string][]), ['erro', ERRO_NA_LIVE] as [TelaId, string]];

const MONTADAS = AMOSTRAS.map(([tela, rota]) => ({ tela, rota, ...casca(rota.split('?')[0]) }));

describe('D-1212 · a capa não fica atrás do cabeçalho de tela', () => {
  it.each(AMOSTRAS)('a rota de amostra de %s cai nela (%s)', (tela, rota) => {
    expect(telaDaRota(rota.split('?')[0])).toBe(tela);
  });

  it.each(MONTADAS)('$tela em $rota: capa e cabeçalho nunca juntos', ({ comCapa, comCabecalho }) => {
    expect(comCapa && comCabecalho).toBe(false);
  });

  // Sem estas duas, a de cima passaria com a casca sem capa ou sem cabeçalho nenhum.
  it('a medida enxerga a capa: Cortes da live e Metadados a pintam', () => {
    expect(MONTADAS.filter((m) => m.comCapa).map((m) => m.tela)).toEqual(['projeto', 'metadados']);
  });

  it('a medida enxerga o cabeçalho: a Biblioteca e Análises o montam', () => {
    const comCabecalho = MONTADAS.filter((m) => m.comCabecalho).map((m) => m.tela);
    expect(comCabecalho).toEqual(expect.arrayContaining(['biblioteca', 'analises']));
  });
});

const css = readFileSync(resolve(__dirname, '../tokens.css'), 'utf-8');

type Rgb = [number, number, number];
type Rgba = [number, number, number, number];

function tema(seletor: string) {
  const i = css.indexOf(seletor);
  if (i < 0) throw new Error(`bloco ausente: ${seletor}`);
  const corpo = css.slice(css.indexOf('{', i) + 1, css.indexOf('}', i));
  const tokens = new Map([...corpo.matchAll(/(--cc-[\w-]+)\s*:\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]));
  return (nome: string): Rgba => {
    const v = tokens.get(`--cc-${nome}`);
    if (!v) throw new Error(`token ausente: --cc-${nome}`);
    const hex = v.match(/^#([0-9a-f]{6})$/i);
    if (hex) {
      const n = parseInt(hex[1], 16);
      return [(n >> 16) & 255, (n >> 8) & 255, n & 255, 1];
    }
    const [r, g, b, a = 1] = v.slice(v.indexOf('(') + 1, v.lastIndexOf(')')).split(',').map(Number);
    return [r, g, b, a];
  };
}

const sobre = ([r, g, b, a]: Rgba, f: Rgb): Rgb => [r * a + f[0] * (1 - a), g * a + f[1] * (1 - a), b * a + f[2] * (1 - a)];

function contraste(a: Rgb, b: Rgb): number {
  const lum = (c: Rgb) => {
    const [r, g, bl] = c.map((v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

/** Bem abaixo das larguras que a aceitação confere (1440 e 1920): quanto mais estreita a
 *  janela, menos pixels tem a folga entre os halos, e o desfoque não encolhe junto. */
const JANELA_ESTREITA_PX = 1024;

/** A faixa horizontal de um halo, em % da janela, e o desfoque em px, pelas classes que a
 *  `Aurora` desenha. */
function halo(html: string, nome: string) {
  const classes = new RegExp(`class="([^"]*bg-\\[var\\(--cc-halo-${nome}\\)\\][^"]*)"`).exec(html)?.[1] ?? '';
  const medida = (lado: string) => {
    const m = new RegExp(`(?:^| )(-?)${lado}-\\[(\\d+)%\\]`).exec(classes);
    return m ? Number(`${m[1]}${m[2]}`) : null;
  };
  const largura = medida('w');
  const esquerda = medida('left');
  const direita = medida('right');
  if (largura === null || (esquerda === null && direita === null)) throw new Error(`halo sem posição: ${nome}`);
  const desfoque = /(?:^| )blur-\[(\d+)px\]/.exec(classes)?.[1];
  if (!desfoque) throw new Error(`halo sem desfoque em px: ${nome}`);
  const inicio = esquerda ?? 100 - direita! - largura;
  return { inicio, fim: inicio + largura, desfoque: Number(desfoque) };
}

describe('D-1212 · o texto do cabeçalho sobre a aurora sem capa', () => {
  // A conta abaixo mede um halo por vez. Isso só vale enquanto os dois não se misturam: não
  // basta as caixas não se tocarem, porque o desfoque espalha cada halo para fora da sua.
  it('entre os dois halos cabem os dois desfoques', () => {
    const html = renderToStaticMarkup(<Aurora />);
    const [iris, menta] = [halo(html, 'iris'), halo(html, 'menta')];
    const folgaPx = ((menta.inicio - iris.fim) / 100) * JANELA_ESTREITA_PX;
    expect(folgaPx).toBeGreaterThanOrEqual(iris.desfoque + menta.desfoque);
  });

  const cabecalho = renderToStaticMarkup(
    <ScreenHeader titulo="Biblioteca de lives" sobretitulo="sobretitulo-sob-medida" sub="subtitulo-sob-medida" />,
  );

  // A conta abaixo lê a cor pela classe. Opacidade ou mistura, no texto ou em quem o envolve,
  // clarearia o texto sem trocar a classe. Sem ações nem busca, o HTML é só o texto e o que o envolve.
  it('nada no cabeçalho enfraquece a cor que a conta lê', () => {
    const classes = [...cabecalho.matchAll(/class="([^"]*)"/g)].flatMap((m) => m[1].split(/\s+/));
    expect(classes.filter((c) => /(?:^|:)(?:opacity|mix-blend)-/.test(c))).toEqual([]);
    expect(cabecalho).not.toContain('style=');
  });

  describe.each(['sobretitulo-sob-medida', 'subtitulo-sob-medida'])('%s', (texto) => {
    const classes = (new RegExp(`class="([^"]*)"[^>]*>${texto}<`).exec(cabecalho)?.[1] ?? '').split(/\s+/);
    const cor = classes.map((c) => /^text-(fg(?:-\d)?|iris(?:-2)?)$/.exec(c)?.[1]).find(Boolean);
    const superficie = classes.map((c) => /^bg-(painel(?:-solido)?)$/.exec(c)?.[1]).find(Boolean);

    it.each(['dark', 'light'])('passa 4,5:1 no tema %s', (qual) => {
      expect(cor, 'o texto declara a cor').toBeDefined();
      const token = tema(`:root[data-theme='${qual}']`);
      const bg = token('bg').slice(0, 3) as Rgb;
      const pior = Math.min(
        ...[bg, sobre(token('halo-iris'), bg), sobre(token('halo-menta'), bg)].map((aurora) => {
          const fundo = superficie ? sobre(token(superficie), aurora) : aurora;
          return contraste(sobre(token(cor!), fundo), fundo);
        }),
      );
      expect(pior, `${cor} sobre ${superficie ?? 'a aurora nua'}`).toBeGreaterThanOrEqual(4.5);
    });
  });
});
