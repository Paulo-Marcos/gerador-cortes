// D-1203 (DIRECAO §8.2, Imagem): "lista com mais de 50 itens usa content-visibility: auto".
// As listas que passam de 50 num canal real estão em LISTAS_LONGAS, cada uma pelo item que
// o `.map` desenha. O pai do `.map` leva a classe `cc-lista-longa` (a regra mora uma vez só,
// no `index.css`) e a altura do miolo do item na variável `--altura-do-item`, sem a qual o
// item pulado teria altura zero e a barra encolheria.
//
// Tabela fica de fora: `content-visibility` não age em `<tr>` (a contenção de tamanho não
// vale para caixa interna de tabela; conferido no Chromium 158). A varredura confere que
// a lista de fora ainda é tabela: virando outra coisa, ela passa a exigir a classe.
//
// Lê o código com o compilador do TypeScript: o JSX multilinha escapa de regex.
import fs from 'node:fs';
import path from 'node:path';
import ts from 'typescript';
import { describe, expect, it } from 'vitest';

const SRC = path.resolve(__dirname, '../../..');

interface ListaLonga {
  tela: string;
  arquivo: string;
  /** A tag que o `.map` devolve: é ela que acha a lista no arquivo. */
  item: string;
  /** Por que fica sem a regra; só para tabela, cujo pai do `.map` é o corpo dela. */
  deFora?: string;
}

const TABELA = '`content-visibility` não age em `<tr>`';

export const LISTAS_LONGAS: ListaLonga[] = [
  { tela: 'Biblioteca, Ver todas as lives', arquivo: 'features/projetos/ListaCompleta.tsx', item: 'ProjetoCardAp' },
  { tela: 'Shorts', arquivo: 'features/shorts/ShortsPage.tsx', item: 'LinhaDoFire' },
  { tela: 'Prontos', arquivo: 'features/shorts/ShortsProntosPage.tsx', item: 'CartaoDaCentral' },
  { tela: 'Ranking', arquivo: 'features/lives/RankingLivesPage.tsx', item: 'RankingRow', deFora: TABELA },
  { tela: 'Buscar lives', arquivo: 'features/lives/LiveSearchPage.tsx', item: 'LiveRow', deFora: TABELA },
];

const CORPO_DE_TABELA = new Set(['tbody', 'TabelaCorpo']);
const ALTURA = /\[--altura-do-item:\d+px\]/;

/** A tag JSX que a função do `.map` devolve, ou `null`. */
function tagDevolvida(funcao: ts.Expression | undefined): string | null {
  if (!funcao || !(ts.isArrowFunction(funcao) || ts.isFunctionExpression(funcao))) return null;
  let corpo: ts.Node | undefined = funcao.body;
  if (corpo && ts.isBlock(corpo)) corpo = corpo.statements.find(ts.isReturnStatement)?.expression;
  while (corpo && ts.isParenthesizedExpression(corpo)) corpo = corpo.expression;
  if (corpo && ts.isJsxElement(corpo)) return corpo.openingElement.tagName.getText();
  if (corpo && ts.isJsxSelfClosingElement(corpo)) return corpo.tagName.getText();
  return null;
}

/** O elemento JSX que envolve o nó: o pai de verdade, na árvore que vai para o DOM. */
function elementoPai(no: ts.Node): ts.JsxOpeningElement | null {
  for (let p = no.parent; p; p = p.parent) {
    if (ts.isJsxElement(p)) return p.openingElement;
  }
  return null;
}

function classesDe(abertura: ts.JsxOpeningElement): string {
  const attr = abertura.attributes.properties
    .filter(ts.isJsxAttribute)
    .find((a) => a.name.getText() === 'className');
  return attr?.initializer?.getText() ?? '';
}

/** O que falta na lista `lista`, lida do código `codigo`. Vazio é "está certa". */
export function faltas(lista: ListaLonga, codigo: string): string[] {
  const sf = ts.createSourceFile(lista.arquivo, codigo, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const pais: ts.JsxOpeningElement[] = [];
  const visitar = (n: ts.Node) => {
    if (
      ts.isCallExpression(n) &&
      ts.isPropertyAccessExpression(n.expression) &&
      n.expression.name.text === 'map' &&
      tagDevolvida(n.arguments[0]) === lista.item
    ) {
      const pai = elementoPai(n);
      if (pai) pais.push(pai);
    }
    ts.forEachChild(n, visitar);
  };
  visitar(sf);

  const onde = `${lista.tela} (${lista.arquivo}, <${lista.item}>)`;
  if (pais.length === 0) return [`${onde}: lista não encontrada; renomeada? Atualize LISTAS_LONGAS`];
  return pais.flatMap((pai) => {
    const tag = pai.tagName.getText();
    const linha = sf.getLineAndCharacterOfPosition(pai.getStart()).line + 1;
    if (lista.deFora) {
      return CORPO_DE_TABELA.has(tag) ? [] : [`${onde}:${linha} deixou de ser tabela (pai <${tag}>): agora cabe a regra`];
    }
    const classes = classesDe(pai);
    const out: string[] = [];
    if (!/(?<![-\w])cc-lista-longa(?![-\w])/.test(classes)) out.push(`${onde}:${linha} sem a classe cc-lista-longa`);
    if (!ALTURA.test(classes)) out.push(`${onde}:${linha} sem a altura do item (--altura-do-item)`);
    return out;
  });
}

/** Quem escreve `content-visibility` fora do `index.css`: a regra tem um dono só. */
export function regraForaDoLugar(arquivo: string, codigo: string): string[] {
  return codigo.split('\n').flatMap((linha, i) =>
    /content-visibility|contentVisibility|contain-intrinsic/.test(linha) ? [`${arquivo}:${i + 1}`] : [],
  );
}

function fontes(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) return e.name === '__tests__' ? [] : fontes(p);
    return /\.(tsx?|css)$/.test(e.name) && !/\.test\./.test(e.name) ? [p] : [];
  });
}

// Na montagem da suíte, como as outras varreduras (D-875): dentro do `it` ela concorria
// com o limite de 5 s num disco frio.
const achados = LISTAS_LONGAS.flatMap((lista) =>
  faltas(lista, fs.readFileSync(path.join(SRC, lista.arquivo), 'utf8')),
);
const foraDoLugar = fontes(SRC)
  .map((f) => path.relative(SRC, f).replace(/\\/g, '/'))
  .filter((f) => f !== 'index.css')
  .flatMap((f) => regraForaDoLugar(f, fs.readFileSync(path.join(SRC, f), 'utf8')));
const indexCss = fs.readFileSync(path.join(SRC, 'index.css'), 'utf8');

describe('lista longa com content-visibility (D-1203)', () => {
  it('a varredura pega lista sem a classe ou sem a altura, e tabela que deixou de ser tabela', () => {
    const lista = (deFora?: string): ListaLonga => ({ tela: 'T', arquivo: 'x.tsx', item: 'Item', deFora });
    const codigo = (pai: string) => `const t = (
      <${pai}>
        {itens.map((i) => (
          <Item key={i} />
        ))}
      </${pai.split(' ')[0]}>
    );`;
    expect(faltas(lista(), codigo('div className="grid gap-3"'))).toEqual([
      'T (x.tsx, <Item>):2 sem a classe cc-lista-longa',
      'T (x.tsx, <Item>):2 sem a altura do item (--altura-do-item)',
    ]);
    expect(faltas(lista(), codigo('div className="cc-lista-longa grid"'))).toEqual([
      'T (x.tsx, <Item>):2 sem a altura do item (--altura-do-item)',
    ]);
    // Nome parecido não vale pela classe.
    expect(faltas(lista(), codigo('div className="cc-lista-longas [--altura-do-item:71px]"'))).toEqual([
      'T (x.tsx, <Item>):2 sem a classe cc-lista-longa',
    ]);
    expect(faltas(lista(), codigo('Lista className="cc-lista-longa p-2 [--altura-do-item:71px]"'))).toEqual([]);
    // A função com corpo em bloco também é lida.
    const comBloco = `const t = <ul className="grid">{itens.map((i) => { return <Item key={i} />; })}</ul>;`;
    expect(faltas(lista(), comBloco)).toHaveLength(2);
    expect(faltas(lista(), `const t = <p>{outros.map((o) => <Outro key={o} />)}</p>;`)).toEqual([
      'T (x.tsx, <Item>): lista não encontrada; renomeada? Atualize LISTAS_LONGAS',
    ]);
    expect(faltas(lista('tabela'), codigo('TabelaCorpo'))).toEqual([]);
    expect(faltas(lista('tabela'), codigo('div className="grid"'))).toEqual([
      'T (x.tsx, <Item>):2 deixou de ser tabela (pai <div>): agora cabe a regra',
    ]);
    expect(regraForaDoLugar('y.tsx', "a\nclassName='[content-visibility:auto]'")).toEqual(['y.tsx:2']);
  });

  it('as cinco listas longas estão cobertas, ou são tabela', () => {
    expect(LISTAS_LONGAS.filter((l) => !l.deFora)).toHaveLength(3);
    expect(achados).toEqual([]);
  });

  it('a regra mora só no index.css, com a altura que guarda o tamanho real', () => {
    expect(foraDoLugar).toEqual([]);
    expect(indexCss).toMatch(
      /\.cc-lista-longa > \* \{\s*content-visibility: auto;\s*contain-intrinsic-size: auto none auto var\(--altura-do-item\);/,
    );
  });

  it('item com foco, menu ou diálogo aberto sai da contenção', () => {
    // O menu "⋯" abre por baixo do item e o diálogo do app não tem portal: contidos, um
    // sai recortado e o outro fica preso no cartão (medido no navegador na D-1203).
    // Recorte por `indexOf`, sem regex: o seletor tem parênteses aninhados (`:is(… :has(…))`).
    const inicio = indexCss.indexOf('.cc-lista-longa > :is(');
    expect(inicio).toBeGreaterThanOrEqual(0);
    const abre = indexCss.indexOf('{', inicio);
    const seletor = indexCss.slice(inicio, abre);
    const corpo = indexCss.slice(abre, indexCss.indexOf('}', abre));
    for (const parte of [':focus-within', "[role='menu']", "[role='dialog']", "[role='alertdialog']"]) {
      expect(seletor).toContain(parte);
    }
    expect(corpo).toContain('content-visibility: visible;');
  });
});
