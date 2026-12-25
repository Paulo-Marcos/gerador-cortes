// D-1231 (sobra da D-1226): com `text-fg/40` no `h1` do `ScreenHeader`, as guardas da D-1212 e
// da D-1226 passavam verdes. A da D-1212 mede o sobretítulo e o subtítulo do componente solto,
// e a da D-1226 só procura opacidade, mistura e filtro: a cor com alfa (`text-*/NN`,
// `[color:...]`) não era vista, e uma cor fraca num pai seria herdada pelo `h1` sem ninguém
// medir. Hoje não há caso real; é guarda.
//
// Aqui a casca é montada rota a rota e cada texto do bloco do cabeçalho (sobretítulo, título e
// subtítulo) é medido com a cor que ele de fato recebe: a do elemento mais de dentro que
// declara uma, com o alfa da classe, ou a da casca. O modelo é o da D-1233: o que mexe na cor e
// ele não conhece reprova. O fundo é a sala sem capa (a D-1212 garante que a capa nunca fica
// atrás do cabeçalho de tela).
//
// Piso de 4,5:1 também no título: o `text-display` é peso 300, fino demais para valer o piso
// de texto grande, como na D-1206. A exceção é a palavra no feixe: 44 px em peso 800 é texto
// grande e negrito para a WCAG (1.4.3), com piso de 3:1.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { ScreenHeader } from '@/upgrade/ScreenHeader';
import { UpgradeShell } from '@/upgrade/UpgradeShell';
import { telaDaRota, type TelaId } from '@/upgrade/upgradeRoutes';
import { descrever, fundosSemCapa, piorSobre, TEMAS, textosDo, type Texto } from './pilhaSobreAurora';

/** Uma URL por tela. O `Record` obriga a tela nova a entrar aqui. */
const ROTA_DE: Record<TelaId, string> = {
  biblioteca: '/projetos',
  projeto: '/projetos/267',
  cortes: '/projetos/267/cortes/7',
  pos: '/projetos/267/post-production',
  metadados: '/projetos/267/metadados',
  revisao: '/projetos/267/final-review',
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

function casca(rota: string): string {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[rota]}>
        <UpgradeShell>
          <div />
        </UpgradeShell>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

/** Os textos do bloco do cabeçalho: tudo o que mora no pai direto do `h1` de tela, com os pais
 *  até a raiz. Vazio quando a tela não monta o cabeçalho. */
function textosDoCabecalho(html: string): Texto[] {
  const textos = textosDo(html);
  const doTitulo = textos.find((t) => t.elementos.some((e) => e.tag === 'h1' && e.classes.includes('text-display')));
  if (!doTitulo) return [];
  const bloco = doTitulo.elementos[doTitulo.elementos.findIndex((e) => e.tag === 'h1') - 1];
  return textos.filter((t) => t.elementos.includes(bloco));
}

const doTitulo = (t: Texto) => t.elementos.some((e) => e.tag === 'h1');

/** 3:1 para o texto grande e negrito (display com peso 700 ou mais); 4,5:1 para o resto. */
function pisoDe(texto: Texto): number {
  const classes = texto.elementos.flatMap((e) => e.classes);
  const peso = classes.filter((c) => /^font-(?:thin|extralight|light|normal|medium|semibold|bold|extrabold|black)$/.test(c)).at(-1);
  return classes.includes('text-display') && /^font-(?:bold|extrabold|black)$/.test(peso ?? '') ? 3 : 4.5;
}

/** O pior contraste sobre a sala sem capa, nos dois temas. */
function piorNosTemas(texto: Texto): number {
  return Math.min(...Object.values(TEMAS).map((t) => piorSobre(t, texto, fundosSemCapa(t))));
}

const AMOSTRAS = Object.entries(ROTA_DE) as [TelaId, string][];

const COM_CABECALHO = AMOSTRAS.flatMap(([tela, rota]) => {
  const textos = textosDoCabecalho(casca(rota));
  return textos.length ? [{ tela, rota, textos }] : [];
});

describe('D-1231 · a cor que o texto do cabeçalho de tela recebe, na casca', () => {
  it.each(AMOSTRAS)('a rota de amostra de %s cai nela (%s)', (tela, rota) => {
    expect(telaDaRota(rota)).toBe(tela);
  });

  it.each(COM_CABECALHO)('$tela em $rota: cada texto do bloco passa o piso nos dois temas', ({ textos }) => {
    for (const texto of textos) expect(piorNosTemas(texto), descrever(texto)).toBeGreaterThanOrEqual(pisoDe(texto));
  });

  // Sem estas, a de cima passaria sem rota nenhuma, sem o título ou parada antes da casca.
  it('a medida acha o cabeçalho na Biblioteca e em Análises', () => {
    expect(COM_CABECALHO.map((m) => m.tela)).toEqual(expect.arrayContaining(['biblioteca', 'analises']));
  });

  it.each(COM_CABECALHO)('$tela: o título entra na medida, com os pais desde a raiz da casca', ({ textos }) => {
    const titulo = textos.filter(doTitulo);
    expect(titulo.length).toBeGreaterThan(0);
    for (const t of titulo) {
      expect(t.elementos[0].classes).toContain('ap');
      expect(t.elementos.some((e) => e.tag === 'main' && e.atributos.id === 'conteudo')).toBe(true);
    }
  });

  it('com subtítulo, os três textos do ScreenHeader são medidos', () => {
    const textos = textosDoCabecalho(
      renderToStaticMarkup(
        <div className="ap">
          <ScreenHeader titulo="Biblioteca de lives" sobretitulo="Produção" sub="219 lives" />
        </div>,
      ),
    );
    expect(textos.map((t) => t.texto)).toEqual(['Produção', 'Biblioteca de', 'lives', '219 lives']);
    expect(textos.map(pisoDe)).toEqual([4.5, 4.5, 4.5, 4.5]);
    for (const texto of textos) expect(piorNosTemas(texto), descrever(texto)).toBeGreaterThanOrEqual(pisoDe(texto));
  });
});

describe('D-1231 · o que a guarda vê no caminho do título', () => {
  const titulo = (pais: string, h1 = '') =>
    textosDoCabecalho(`<div class="ap"><div class="${pais}"><div><h1 class="text-display ${h1}">Título</h1></div></div></div>`);

  it('sem cor declarada, o título herda a da casca e passa', () => {
    const [texto] = titulo('');
    expect(descrever(texto)).toBe('Título: fg sobre a aurora nua');
    expect(piorNosTemas(texto)).toBeGreaterThanOrEqual(4.5);
  });

  it('a cor com alfa no próprio título reprova', () => {
    expect(piorNosTemas(titulo('', 'text-fg/40')[0])).toBeLessThan(4.5);
    expect(piorNosTemas(titulo('', 'text-fg/[.4]')[0])).toBeLessThan(4.5);
  });

  it('a cor fraca num pai é herdada pelo título e reprova', () => {
    expect(piorNosTemas(titulo('text-fg/40')[0])).toBeLessThan(4.5);
  });

  it('o pai com cor fraca não vence o título que declara a dele', () => {
    expect(piorNosTemas(titulo('text-fg/40', 'text-fg')[0])).toBeGreaterThanOrEqual(4.5);
  });

  it.each(['[color:rgba(255,255,255,.4)]', 'text-[#ffffff66]', 'text-transparent', 'opacity-60'])(
    '%s num pai reprova: o modelo não sabe medir',
    (classe) => {
      expect(() => piorNosTemas(titulo(classe)[0])).toThrow();
    },
  );

  it('a cor posta à mão no style reprova', () => {
    const [texto] = textosDoCabecalho(
      '<div class="ap"><main style="color:rgba(255,255,255,.4)"><div><h1 class="text-display">Título</h1></div></main></div>',
    );
    expect(() => piorNosTemas(texto)).toThrow(/cor posta à mão/);
  });
});
