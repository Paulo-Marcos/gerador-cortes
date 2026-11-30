// D-1208 (DIRECAO §8.2 Formulário): o leitor dos diálogos do app. Para cada `<Dialog>`,
// `<Modal>` ou caixa com `role="dialog"` própria, segue o JSX pelos componentes e hooks
// que o miolo usa (no arquivo e pelos imports de `src/`) e responde duas perguntas: há
// campo editável lá dentro? a caixa declara pendência (o `pendente` de quem a desenha, ou
// um `useAlteracaoPendente` no miolo)? O gancho em quem RENDERIZA o diálogo não conta:
// ele só chega ao guarda de quem é descendente da caixa.
// Lê com o compilador do TypeScript: o campo costuma morar a dois arquivos de distância.
import fs from 'node:fs';
import path from 'node:path';
import ts from 'typescript';

/** O arquivo pelo caminho relativo a `src/`, ou `null` quando ele não existe. */
export type LeitorDeFonte = (arquivo: string) => string | null;

export interface DialogoLido {
  arquivo: string;
  /** A função de topo que desenha o diálogo. */
  dono: string;
  /** `true` quando a caixa é própria (`role="dialog"`), fora do guarda do `Dialog`. */
  proprio: boolean;
  /** `true` quando a caixa própria é a `CaixaGuardada`, que tem guarda. */
  guardada: boolean;
  campos: string[];
  declara: boolean;
  /** `true` quando o miolo vem de `{children}`: quem tem o campo é quem chama. */
  repassaFilhos: boolean;
}

const SRC = path.resolve(__dirname, '../../..');

export const lerDoDisco: LeitorDeFonte = (arquivo) => {
  const caminho = path.join(SRC, arquivo);
  return fs.existsSync(caminho) && fs.statSync(caminho).isFile() ? fs.readFileSync(caminho, 'utf8') : null;
};

const GUARDADAS = new Set(['Dialog', 'Modal']);
/** A moldura em si: o que está dentro dela é de quem a chama. */
const MOLDURAS = new Set(['components/ui/dialog.tsx', 'components/ui/modal.tsx', 'components/ui/caixa-guardada.tsx']);
const CAMPOS_CRUS = new Set(['input', 'textarea', 'select']);
/** Os primitivos de `components/ui` que são campo: não se entra neles. */
const PRIMITIVOS_DE_CAMPO = new Set(['Input', 'Textarea', 'Select', 'Checkbox', 'Switch', 'Radio', 'Busca', 'Slider']);
const NAO_SE_EDITA = new Set(['"hidden"', '"button"', '"submit"', '"reset"']);

interface Modulo {
  arquivo: string;
  fonte: ts.SourceFile;
  /** Nome local → declaração de topo (função, const, classe). */
  locais: Map<string, ts.Node>;
  /** Nome local → de onde vem. */
  importados: Map<string, { de: string; nome: string }>;
  /** `export { a } from './b'` e `export * from './b'`. */
  repasses: { de: string; nomes: Map<string, string> | null }[];
}

function resolver(leitor: LeitorDeFonte, de: string, especificador: string): string | null {
  const base = especificador.startsWith('@/')
    ? especificador.slice(2)
    : especificador.startsWith('.')
      ? path.posix.join(path.posix.dirname(de), especificador)
      : null;
  if (base === null) return null;
  return (
    [`${base}.tsx`, `${base}.ts`, `${base}/index.tsx`, `${base}/index.ts`, base].find(
      (c) => /\.tsx?$/.test(c) && leitor(c) !== null,
    ) ?? null
  );
}

function lerModulo(arquivo: string, codigo: string): Modulo {
  const fonte = ts.createSourceFile(arquivo, codigo, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const modulo: Modulo = { arquivo, fonte, locais: new Map(), importados: new Map(), repasses: [] };
  for (const no of fonte.statements) {
    if (ts.isImportDeclaration(no)) anotarImport(modulo, no);
    else if (ts.isExportDeclaration(no)) anotarRepasse(modulo, no);
    else if (ts.isFunctionDeclaration(no) || ts.isClassDeclaration(no)) {
      if (no.name) modulo.locais.set(no.name.text, no);
    } else if (ts.isVariableStatement(no)) {
      for (const d of no.declarationList.declarations) {
        if (ts.isIdentifier(d.name)) modulo.locais.set(d.name.text, d);
      }
    }
  }
  return modulo;
}

function anotarImport(modulo: Modulo, no: ts.ImportDeclaration) {
  const clausula = no.importClause;
  if (!clausula || clausula.isTypeOnly) return;
  const de = (no.moduleSpecifier as ts.StringLiteral).text;
  if (clausula.name) modulo.importados.set(clausula.name.text, { de, nome: 'default' });
  const nomeados = clausula.namedBindings;
  if (nomeados && ts.isNamedImports(nomeados)) {
    for (const e of nomeados.elements) {
      if (!e.isTypeOnly) modulo.importados.set(e.name.text, { de, nome: (e.propertyName ?? e.name).text });
    }
  }
}

function anotarRepasse(modulo: Modulo, no: ts.ExportDeclaration) {
  if (!no.moduleSpecifier || no.isTypeOnly) return;
  const de = (no.moduleSpecifier as ts.StringLiteral).text;
  const nomes =
    no.exportClause && ts.isNamedExports(no.exportClause)
      ? new Map(no.exportClause.elements.map((e) => [e.name.text, (e.propertyName ?? e.name).text]))
      : null;
  modulo.repasses.push({ de, nomes });
}

function atributos(no: ts.JsxOpeningLikeElement): Map<string, string> {
  return new Map(
    no.attributes.properties
      .filter(ts.isJsxAttribute)
      .map((a) => [a.name.getText(), a.initializer?.getText() ?? 'true']),
  );
}

/** O campo que esta tag é, ou `null`. Só de leitura não se edita. */
function campoDaTag(tag: string, attrs: Map<string, string>): string | null {
  if (attrs.has('readOnly')) return null;
  if (attrs.has('contentEditable')) return `<${tag} contentEditable>`;
  if (!CAMPOS_CRUS.has(tag) && !PRIMITIVOS_DE_CAMPO.has(tag)) return null;
  if (NAO_SE_EDITA.has(attrs.get('type') ?? '')) return null;
  return `<${tag}${attrs.has('name') ? ` name=${attrs.get('name')}` : ''}>`;
}

const ehDialogo = (no: ts.Node): no is ts.JsxElement | ts.JsxSelfClosingElement =>
  (ts.isJsxElement(no) && GUARDADAS.has(no.openingElement.tagName.getText())) ||
  (ts.isJsxSelfClosingElement(no) && GUARDADAS.has(no.tagName.getText()));

const abertura = (no: ts.Node): ts.JsxOpeningLikeElement | null =>
  ts.isJsxElement(no) ? no.openingElement : ts.isJsxSelfClosingElement(no) ? no : null;

const ehCaixaPropria = (no: ts.Node) => {
  const tag = abertura(no);
  return !!tag && /^"(alert)?dialog"$/.test(atributos(tag).get('role') ?? '');
};

/** O identificador é só o nome de uma propriedade, de um atributo ou de um tipo? */
function ehSoNome(no: ts.Identifier): boolean {
  const pai = no.parent;
  return (
    (ts.isPropertyAccessExpression(pai) && pai.name === no) ||
    (ts.isPropertyAssignment(pai) && pai.name === no) ||
    (ts.isJsxAttribute(pai) && pai.name === no) ||
    ts.isTypeReferenceNode(pai) ||
    ts.isJsxClosingElement(pai)
  );
}

export function criarLeitorDeDialogos(leitor: LeitorDeFonte) {
  const cache = new Map<string, Modulo | null>();
  const modulo = (arquivo: string) => {
    if (!cache.has(arquivo)) {
      const codigo = leitor(arquivo);
      cache.set(arquivo, codigo === null ? null : lerModulo(arquivo, codigo));
    }
    return cache.get(arquivo)!;
  };

  /** A declaração de `nome` exportada por `arquivo`, atravessando os `index.ts`. */
  function exportado(arquivo: string, nome: string, vistos = new Set<string>()): [Modulo, ts.Node] | null {
    const m = modulo(arquivo);
    if (!m || vistos.has(`${arquivo}#${nome}`)) return null;
    vistos.add(`${arquivo}#${nome}`);
    const local = m.locais.get(nome);
    if (local) return [m, local];
    for (const r of m.repasses) {
      if (r.nomes && !r.nomes.has(nome)) continue;
      const alvo = resolver(leitor, arquivo, r.de);
      const achado = alvo && exportado(alvo, r.nomes?.get(nome) ?? nome, vistos);
      if (achado) return achado;
    }
    return null;
  }

  function declaracaoDe(m: Modulo, nome: string): [Modulo, ts.Node] | null {
    const local = m.locais.get(nome);
    if (local) return [m, local];
    const importado = m.importados.get(nome);
    const alvo = importado && resolver(leitor, m.arquivo, importado.de);
    return alvo && !MOLDURAS.has(alvo) ? exportado(alvo, importado.nome) : null;
  }

  /** As variáveis com JSX dentro da função que desenha o diálogo (`const corpo = <…/>`). */
  function variaveisDe(dono: ts.Node): Map<string, ts.Node> {
    const mapa = new Map<string, ts.Node>();
    const visitar = (no: ts.Node) => {
      if (ts.isVariableDeclaration(no) && ts.isIdentifier(no.name) && no.initializer) {
        mapa.set(no.name.text, no.initializer);
      } else if (ts.isFunctionDeclaration(no) && no.name) mapa.set(no.name.text, no);
      ts.forEachChild(no, visitar);
    };
    ts.forEachChild(dono, visitar);
    return mapa;
  }

  function seguirMiolo(origem: Modulo, dono: ts.Node, raiz: ts.Node, lido: DialogoLido) {
    const vistos = new Set<ts.Node>([dono]);
    const doDono = variaveisDe(dono);
    const campos = new Set<string>();
    const visitar = (no: ts.Node, m: Modulo, noDono: boolean) => {
      // Outro diálogo tem o seu próprio guarda: o miolo dele não é deste.
      if (no !== raiz && ehDialogo(no)) return;
      const tag = abertura(no);
      if (tag) {
        const campo = campoDaTag(tag.tagName.getText(), atributos(tag));
        if (campo) campos.add(`${m.arquivo} ${campo}`);
      }
      if (ts.isCallExpression(no) && no.expression.getText() === 'useAlteracaoPendente') lido.declara = true;
      if (noDono && ts.isJsxExpression(no) && no.expression?.getText().endsWith('children')) {
        lido.repassaFilhos = true;
      }
      if (ts.isIdentifier(no) && !ehSoNome(no) && !PRIMITIVOS_DE_CAMPO.has(no.text)) {
        const variavel = noDono ? doDono.get(no.text) : undefined;
        const alvo: [Modulo, ts.Node] | null = variavel ? [m, variavel] : declaracaoDe(m, no.text);
        if (alvo && !vistos.has(alvo[1])) {
          vistos.add(alvo[1]);
          visitar(alvo[1], alvo[0], !!variavel);
        }
      }
      ts.forEachChild(no, (filho) => visitar(filho, m, noDono));
    };
    visitar(raiz, origem, true);
    lido.campos = [...campos].sort();
  }

  return function dialogosDe(arquivo: string): DialogoLido[] {
    const m = modulo(arquivo);
    if (!m || MOLDURAS.has(arquivo)) return [];
    const lidos: DialogoLido[] = [];
    for (const [nome, dono] of m.locais) {
      const procurar = (no: ts.Node) => {
        const proprio = ehCaixaPropria(no);
        if (ehDialogo(no) || proprio) {
          const tag = abertura(no)!;
          const lido: DialogoLido = {
            arquivo,
            dono: nome,
            proprio,
            guardada: tag.tagName.getText() === 'CaixaGuardada',
            campos: [],
            declara: !proprio && atributos(tag).has('pendente'),
            repassaFilhos: false,
          };
          seguirMiolo(m, dono, no, lido);
          lidos.push(lido);
        }
        ts.forEachChild(no, procurar);
      };
      procurar(dono);
    }
    return lidos;
  };
}
