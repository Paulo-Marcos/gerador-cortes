// D-1134: a paleta de acento (F-024) saiu na D-1128/D-1133. O módulo que a
// aplicava no boot (`hooks/usePalette`) e as classes `wb-palette-*` não podem
// voltar: o acento da Sala escura é fixo.

import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';

const TESTES = /(__tests__\/|\.test\.tsx?$)/;
const RESTOS = /\busePalette\b|\bbootstrapPalette\b|wb-palette/;

describe('sem usePalette (D-1134)', () => {
  // A varredura roda na montagem da suíte (D-1248): dentro do `it` ela
  // concorria com o limite de 5 s e estourava com a máquina carregada.
  const arquivos = execFileSync('git', ['ls-files', 'src', 'index.html'], { encoding: 'utf8', timeout: 60_000 })
    .split('\n')
    .filter((caminho) => /\.(tsx?|css|html)$/.test(caminho) && !TESTES.test(caminho) && existsSync(caminho));
  const comResto = arquivos.filter((caminho) => RESTOS.test(readFileSync(caminho, 'utf8')));

  it('o módulo hooks/usePalette não existe', () => {
    expect(existsSync('src/hooks/usePalette.ts')).toBe(false);
  });

  it('nenhum código nem folha de estilo cita a paleta de acento', () => {
    expect(comResto).toEqual([]);
  });
});
