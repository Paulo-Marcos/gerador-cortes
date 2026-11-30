// D-1193: o `data-sala` tirava o controle do reset da casca antiga (upgrade.css). A casca foi
// apagada na D-1191 e nada mais lê o atributo: emitir de novo é marca morta no DOM.
// Linha de base zero em todo o código de `src` (os testes ficam de fora: eles citam o nome).
import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

const SRC = path.resolve(__dirname, '../../..');
// Atributo, seletor, variante do Tailwind (`data-[sala]`) e leitura por `dataset`.
const MARCADOR = /data-sala\b|data-\[sala\b|dataset\.sala\b|dataset\[['"]sala['"]\]/;

function arquivos(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) return e.name === '__tests__' ? [] : arquivos(p);
    return /\.(tsx?|css)$/.test(e.name) && !/\.test\./.test(e.name) ? [p] : [];
  });
}

describe('sem data-sala (D-1193)', () => {
  // A varredura roda na montagem da suíte (D-1248): dentro do `it` ela
  // concorria com o limite de 5 s e estourava com a máquina carregada.
  const achados = arquivos(SRC).flatMap((arquivo) =>
    fs
      .readFileSync(arquivo, 'utf8')
      .split('\n')
      .flatMap((linha, i) => (MARCADOR.test(linha) ? [`${path.relative(SRC, arquivo)}:${i + 1}`] : [])),
  );

  it('nenhum arquivo de src emite nem lê o marcador', () => {
    expect(achados).toEqual([]);
  });
});
