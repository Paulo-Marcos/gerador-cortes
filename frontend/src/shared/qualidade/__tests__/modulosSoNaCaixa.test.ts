// O import sem extensão tenta `.ts` antes de `.tsx`, e o Windows ignora a caixa do nome. Com
// `CorrecaoDoBruto.tsx` ao lado de `correcaoDoBruto.ts`, o `./CorrecaoDoBruto` abria lá o
// arquivo errado: o build da PROD quebrou com MISSING_EXPORT, e o CI, que compila no Linux,
// passou verde. Esta guarda compara os nomes como o Windows os vê, em qualquer sistema.
import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

const RAIZ = path.resolve(__dirname, '../../../../..');
const PASTAS = ['frontend/src', 'video-renderer/src'];

/** O que o Vite completa sozinho num import sem extensão (`resolve.extensions`). */
const MODULO = /\.(mjs|js|mts|ts|jsx|tsx|json)$/;

/** O caminho que o import escreve, como o Windows o compara: sem extensão, `/index` nem caixa. */
const comoOWindowsLe = (arquivo: string) =>
  arquivo.replace(MODULO, '').toLowerCase().replace(/\/index$/, '');

/** Os grupos de módulos que o mesmo import sem extensão alcança. */
export function modulosQueSeConfundem(arquivos: string[]): string[] {
  const porCaminho = new Map<string, string[]>();
  for (const arquivo of arquivos.filter((a) => MODULO.test(a))) {
    const caminho = comoOWindowsLe(arquivo);
    porCaminho.set(caminho, [...(porCaminho.get(caminho) ?? []), arquivo]);
  }
  return [...porCaminho.values()].filter((g) => g.length > 1).map((g) => g.sort().join(' + '));
}

const arquivos = PASTAS.map((pasta) =>
  fs
    .readdirSync(path.join(RAIZ, pasta), { recursive: true, encoding: 'utf8' })
    .map((f) => `${pasta}/${f.replace(/\\/g, '/')}`),
);

describe('módulos que o Windows confunde', () => {
  it('a varredura pega o par que só difere na caixa, na extensão ou no /index', () => {
    expect(modulosQueSeConfundem(['a/CorrecaoDoBruto.tsx', 'a/correcaoDoBruto.ts'])).toEqual([
      'a/CorrecaoDoBruto.tsx + a/correcaoDoBruto.ts',
    ]);
    expect(modulosQueSeConfundem(['a/Mapa.ts', 'a/Mapa.tsx'])).toEqual(['a/Mapa.ts + a/Mapa.tsx']);
    expect(modulosQueSeConfundem(['A/x.ts', 'a/X.ts'])).toEqual(['A/x.ts + a/X.ts']);
    expect(modulosQueSeConfundem(['a/Mapa/index.ts', 'a/mapa.tsx'])).toEqual(['a/Mapa/index.ts + a/mapa.tsx']);
  });

  it('nome diferente, outra pasta e arquivo que não é módulo passam', () => {
    expect(
      modulosQueSeConfundem([
        'a/CorrecaoDoBruto.tsx',
        'a/dizerCorrecao.ts',
        'b/correcaoDoBruto.ts',
        'a/correcaoDoBruto.css',
        'a/correcaoDoBruto.test.tsx',
      ]),
    ).toEqual([]);
  });

  it('frontend/src e video-renderer/src não têm nenhum par', () => {
    for (const daPasta of arquivos) expect(daPasta.length).toBeGreaterThan(50);
    expect(modulosQueSeConfundem(arquivos.flat())).toEqual([]);
  });
});
