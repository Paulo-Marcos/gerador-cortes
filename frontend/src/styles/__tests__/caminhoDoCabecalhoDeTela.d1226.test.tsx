// D-1226 (sobra da D-1212): a conta de contraste do cabeçalho de tela lê a cor pela classe, e
// só vale se nada apagar o texto por outro caminho. O teste da D-1212 olha o `ScreenHeader`
// sozinho; este monta a casca, parte do `h1` e confere quem o envolve até a raiz, além do bloco
// de texto (sobretítulo, h1 e subtítulo). O que está ao lado (busca, ações) fica de fora: o
// botão desativado é apagado de propósito. A guarda lê o HTML: regra de folha de estilo que
// alcance o caminho, e o que o App põe em volta da casca, passam por ela.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { ScreenHeader } from '@/upgrade/ScreenHeader';
import { UpgradeShell } from '@/upgrade/UpgradeShell';
import { telaDaRota, type TelaId } from '@/upgrade/upgradeRoutes';

/** Opacidade, mistura e a família `filter` do Tailwind, como utilitário ou propriedade
 *  arbitrária, com ou sem variante. O `backdrop-*` mexe no que está atrás, não no texto. */
const CLASSE_QUE_APAGA =
  /(?:^|:)!?-?(?:(?:text-opacity|opacity|mix-blend|brightness|contrast|saturate|hue-rotate)-|(?:filter|blur|grayscale|invert|sepia)(?:-|!?$)|\[(?:opacity|filter|-webkit-filter|mix-blend-mode):)/;
const ESTILO_QUE_APAGA = /(?:^|;)\s*(?:opacity|filter|-webkit-filter|mix-blend-mode)\s*:/;

type No = { tag: string; id: string; classes: string[]; estilo: string; pai: No | null };

/** Os elementos do HTML estático, cada um com o pai. Basta casar abre e fecha: o React escapa
 *  `<` e `>` em texto e atributo, e fecha em si mesmo o elemento vazio. */
function elementos(html: string): No[] {
  const todos: No[] = [];
  const abertos: No[] = [];
  for (const [, fecha, tag, atributos] of html.matchAll(/<(\/?)([a-zA-Z][\w-]*)((?:"[^"]*"|[^">])*)>/g)) {
    if (fecha) {
      abertos.pop();
      continue;
    }
    const valor = (nome: string) => new RegExp(`(?:^| )${nome}="([^"]*)"`).exec(atributos)?.[1] ?? '';
    const pai = abertos.at(-1) ?? null;
    const no: No = { tag, id: valor('id'), classes: valor('class').split(/\s+/), estilo: valor('style'), pai };
    todos.push(no);
    if (!atributos.endsWith('/')) abertos.push(no);
  }
  return todos;
}

function comOsPais(no: No | null): No[] {
  return no ? [no, ...comOsPais(no.pai)] : [];
}

/** O que decide a cor vista no texto do cabeçalho: os pais do `h1` até a raiz e tudo o que o
 *  bloco de texto (o pai direto do `h1`) contém. `null` quando a tela não monta o cabeçalho. */
function caminhoDoTexto(html: string) {
  const todos = elementos(html);
  const h1 = todos.find((no) => no.tag === 'h1' && no.classes.includes('text-display'));
  if (!h1) return null;
  const pais = comOsPais(h1.pai);
  const bloco = todos.filter((no) => comOsPais(no).includes(h1.pai!));
  return { pais, bloco, nos: [...new Set([...pais, ...bloco])] };
}

function apagam(nos: No[]): string[] {
  return nos.flatMap((no) => {
    const nome = no.id ? `${no.tag}#${no.id}` : `${no.tag}.${no.classes.slice(0, 3).join('.')}`;
    const classes = no.classes.filter((c) => CLASSE_QUE_APAGA.test(c)).map((c) => `${nome}: ${c}`);
    return ESTILO_QUE_APAGA.test(no.estilo) ? [...classes, `${nome}: style="${no.estilo}"`] : classes;
  });
}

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

const AMOSTRAS = Object.entries(ROTA_DE) as [TelaId, string][];

const COM_CABECALHO = AMOSTRAS.flatMap(([tela, rota]) => {
  const caminho = caminhoDoTexto(casca(rota));
  return caminho ? [{ tela, rota, ...caminho }] : [];
});

describe('D-1226 · nada no caminho apaga o texto do cabeçalho de tela', () => {
  it.each(AMOSTRAS)('a rota de amostra de %s cai nela (%s)', (tela, rota) => {
    expect(telaDaRota(rota)).toBe(tela);
  });

  it.each(COM_CABECALHO)('$tela em $rota: do texto até a raiz da casca', ({ nos }) => {
    expect(apagam(nos)).toEqual([]);
  });

  // Sem estas duas, a de cima passaria sem rota nenhuma, ou parada antes da casca.
  it('a medida acha o cabeçalho na Biblioteca e em Análises', () => {
    expect(COM_CABECALHO.map((m) => m.tela)).toEqual(expect.arrayContaining(['biblioteca', 'analises']));
  });

  it.each(COM_CABECALHO)('$tela: o caminho passa pelo main e chega à raiz da casca', ({ pais }) => {
    expect(pais.some((no) => no.tag === 'main' && no.id === 'conteudo')).toBe(true);
    expect(pais.at(-1)?.classes).toContain('ap');
  });

  it('o bloco da Biblioteca na casca traz o sobretítulo', () => {
    const { bloco } = COM_CABECALHO.find((m) => m.tela === 'biblioteca')!;
    expect(bloco.some((no) => no.tag === 'p' && no.classes.includes('text-iris'))).toBe(true);
  });

  // A casca montada sem tela não declara subtítulo: o bloco inteiro é medido com os três textos.
  it('o bloco do ScreenHeader com sobretítulo, título e subtítulo', () => {
    const caminho = caminhoDoTexto(
      renderToStaticMarkup(<ScreenHeader titulo="Biblioteca de lives" sobretitulo="Produção" sub="219 lives" />),
    )!;
    expect(caminho.bloco.filter((no) => no.tag === 'p')).toHaveLength(2);
    expect(apagam(caminho.nos)).toEqual([]);
  });
});

describe('D-1226 · o que a medida chama de apagar', () => {
  it.each([
    'opacity-50',
    'dark:opacity-60',
    'text-opacity-50',
    'mix-blend-multiply',
    'brightness-50',
    'contrast-50',
    'saturate-0',
    'hue-rotate-90',
    'grayscale',
    'invert',
    'sepia',
    'blur-sm',
    'filter',
    '!opacity-50',
    'hover:!brightness-50',
    '[opacity:0.5]',
    '[filter:brightness(.5)]',
    '[mix-blend-mode:soft-light]',
    '[&amp;&gt;p]:[opacity:0.5]',
  ])('%s apaga', (classe) => {
    expect(apagam(elementos(`<p class="mb-1 ${classe}">x</p>`))).toEqual([`p.mb-1.${classe}: ${classe}`]);
  });

  it.each([
    'text-iris',
    'text-fg-2',
    'bg-painel',
    'backdrop-blur-md',
    'backdrop-filter',
    '[backdrop-filter:blur(2px)]',
    'transition-opacity',
    'bg-opacity-50',
    'invisible',
    'drop-shadow-sm',
  ])('%s não apaga', (classe) => {
    expect(apagam(elementos(`<p class="mb-1 ${classe}">x</p>`))).toEqual([]);
  });

  it.each(['opacity:0.5', 'color:red;filter:brightness(.5)', 'mix-blend-mode:multiply'])('style="%s" apaga', (estilo) => {
    expect(apagam(elementos(`<main id="conteudo" style="${estilo}"></main>`))).toEqual([`main#conteudo: style="${estilo}"`]);
  });

  it('a variável da casca no style não apaga', () => {
    expect(apagam(elementos('<div style="--colunas:244px 1fr"></div>'))).toEqual([]);
  });

  // O irmão do cabeçalho e o filho dele não entram no caminho; o pai e o avô entram.
  it('o caminho pega os pais e o bloco de texto, e deixa o que está ao lado', () => {
    const html =
      '<div class="opacity-10"><div><div><h1 class="text-display">x</h1><br/><p class="opacity-20">y</p></div>' +
      '<button class="opacity-30">z</button></div></div>';
    expect(apagam(caminhoDoTexto(html)!.nos).map((a) => a.split(': ')[1]).sort()).toEqual(['opacity-10', 'opacity-20']);
  });
});
