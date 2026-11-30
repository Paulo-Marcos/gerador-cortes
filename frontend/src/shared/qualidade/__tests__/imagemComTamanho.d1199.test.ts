// D-1199 (DIRECAO §8.2 Imagem): todo `<img>` diz `width`, `height`, `loading="lazy"` e `alt`.
// `width`/`height` são a proporção que o navegador reserva antes de a imagem chegar (sem salto
// de layout); o tamanho na tela continua vindo do CSS. `<ImagemAmpliavel>` entra na regra
// porque é ela quem desenha o `<img>` com a proporção de quem a chama.
// Lê o código com o compilador do TypeScript: o JSX multilinha escapa de regex.
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import ts from 'typescript';
import { describe, expect, it } from 'vitest';

const SRC = path.resolve(__dirname, '../../..');
const COM_TAMANHO = new Set(['img', 'ImagemAmpliavel', 'ImagemAmpliada']);

function arquivosDaTela(): string[] {
  return execFileSync('git', ['ls-files', '.'], { cwd: SRC, encoding: 'utf8', timeout: 30_000 })
    .split('\n')
    .filter((f) => f.endsWith('.tsx') && !/__tests__|\.test\./.test(f));
}

/** A proporção que o CSS escrito no próprio elemento impõe à caixa; `null` se ele não diz. */
function proporcaoDoCss(css: string): number | null {
  if (/\baspect-video\b/.test(css)) return 16 / 9;
  if (/\baspect-square\b/.test(css)) return 1;
  const livre = /\baspect-\[(\d+)\/(\d+)\]/.exec(css) ?? /aspectRatio: '(\d+) \/ (\d+)'/.exec(css);
  if (livre) return Number(livre[1]) / Number(livre[2]);
  const altura = /(?<![-\w])h-(\d+)(?![-\w/.])/.exec(css);
  const largura = /(?<![-\w])w-(\d+)(?![-\w/.])/.exec(css);
  return altura && largura ? Number(largura[1]) / Number(altura[1]) : null;
}

const numero = (valor: string | undefined) => {
  const achado = /^\{(\d+)\}$/.exec(valor ?? '');
  return achado ? Number(achado[1]) : null;
};

export function faltas(arquivo: string, codigo: string): string[] {
  const sf = ts.createSourceFile(arquivo, codigo, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const out: string[] = [];
  const visitar = (n: ts.Node) => {
    if (ts.isJsxOpeningElement(n) || ts.isJsxSelfClosingElement(n)) {
      const tag = n.tagName.getText();
      if (COM_TAMANHO.has(tag)) {
        const attrs = new Map(
          n.attributes.properties
            .filter(ts.isJsxAttribute)
            .map((a) => [a.name.getText(), a.initializer?.getText() ?? 'true']),
        );
        const onde = `${arquivo}:${sf.getLineAndCharacterOfPosition(n.getStart()).line + 1} <${tag}>`;
        for (const nome of ['width', 'height']) {
          const valor = attrs.get(nome);
          if (!valor || valor === '""') out.push(`${onde} sem ${nome}`);
        }
        if (tag === 'img') {
          if (attrs.get('loading') !== '"lazy"') out.push(`${onde} sem loading="lazy"`);
          if (!attrs.has('alt')) out.push(`${onde} sem alt`);
        }
        const css = ['className', 'imgClassName', 'imgStyle']
          .map((nome) => attrs.get(nome) ?? '')
          .join(' ');
        const [largura, altura] = [numero(attrs.get('width')), numero(attrs.get('height'))];
        const naTela = proporcaoDoCss(css);
        if (largura && altura && naTela && Math.abs(largura / altura - naTela) > 0.02) {
          out.push(`${onde} declara ${largura}x${altura}, que não é a proporção do CSS`);
        }
      }
    }
    ts.forEachChild(n, visitar);
  };
  visitar(sf);
  return out;
}

describe('imagem com tamanho declarado (D-1199)', () => {
  // A varredura roda na montagem da suíte (D-1248): dentro do `it` ela
  // concorria com o limite de 5 s e estourava com a máquina carregada.
  const arquivos = arquivosDaTela();
  // Só interpreta quem cita uma das tags: o compilador em todos os arquivos é caro à toa.
  const comImagem = arquivos
    .map((f) => [f, fs.readFileSync(path.join(SRC, f), 'utf8')] as const)
    .filter(([, codigo]) => /<(img|ImagemAmpli)/.test(codigo));
  const semTamanho = comImagem.flatMap(([f, codigo]) => faltas(f, codigo));

  it('acusa a falta de width, height, lazy e alt, e a proporção trocada', () => {
    const codigo = `const t = (
      <>
        <img src="a" alt="" loading="lazy" />
        <img src="a" width={16} height={9} />
        <img src="a" alt="" width={16} height={9} loading="eager" />
        <img src="a" alt="" width={1280} height={720} loading="lazy" className="aspect-square w-full" />
        <img src="a" alt="" width={32} height={32} loading="lazy" className="size-8" />
        <ImagemAmpliavel src="a" alt="" imgClassName="h-16 w-9" />
        <ImagemAmpliavel src="a" alt="" width={1080} height={1920} imgClassName="h-16 w-9" />
      </>
    );`;
    expect(faltas('x.tsx', codigo)).toEqual([
      'x.tsx:3 <img> sem width',
      'x.tsx:3 <img> sem height',
      'x.tsx:4 <img> sem loading="lazy"',
      'x.tsx:4 <img> sem alt',
      'x.tsx:5 <img> sem loading="lazy"',
      'x.tsx:6 <img> declara 1280x720, que não é a proporção do CSS',
      'x.tsx:8 <ImagemAmpliavel> sem width',
      'x.tsx:8 <ImagemAmpliavel> sem height',
    ]);
  });

  it('nenhuma imagem do app está sem width, height, loading ou alt', () => {
    expect(arquivos.length).toBeGreaterThan(100);
    expect(comImagem.length).toBeGreaterThan(10);
    expect(semTamanho).toEqual([]);
  });
});
