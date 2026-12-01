import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { afterAll, describe, expect, it } from 'vitest';

// D-1256: o `assentar()` do `domDeElementos` (D-1248) espera a fila do `scheduler`
// esvaziar agendando um callback ocioso nela. Isso só funciona se o `scheduler` que o
// teste importa (resolvido a partir do frontend) for o MESMO arquivo que o react-dom
// carrega (resolvido a partir da pasta do react-dom). Uma cópia aninhada em
// `react-dom/node_modules/scheduler` — bump isolado do Dependabot, ou um react-dom que
// peça outra faixa — faria o teste esperar numa fila vazia, sem erro nenhum, e a
// intermitência do `guardaDaPagina.d1205` voltaria calada.

/** Onde o `scheduler` resolve visto da raiz e visto do react-dom instalado nela. */
function localizarSchedulers(raiz: string) {
  const daRaiz = createRequire(path.join(raiz, 'package.json'));
  const doReactDom = createRequire(daRaiz.resolve('react-dom'));
  // realpath: um link (npm link, pnpm) não pode passar por cópia diferente nem igual.
  return {
    daRaiz: realpathSync(daRaiz.resolve('scheduler')),
    doReactDom: realpathSync(doReactDom.resolve('scheduler')),
  };
}

const FRONTEND = path.resolve(__dirname, '../../../..');

describe('um scheduler só (D-1256)', () => {
  it('o scheduler do teste é o mesmo arquivo que o react-dom carrega', () => {
    const { daRaiz, doReactDom } = localizarSchedulers(FRONTEND);
    expect(doReactDom).toBe(daRaiz);
  });

  describe('controle: a comparação acusa uma cópia aninhada', () => {
    const temporarias: string[] = [];
    afterAll(() => temporarias.forEach((t) => rmSync(t, { recursive: true, force: true })));

    const pacote = (pasta: string, nome: string, versao: string) => {
      mkdirSync(pasta, { recursive: true });
      writeFileSync(path.join(pasta, 'package.json'), JSON.stringify({ name: nome, version: versao }));
      writeFileSync(path.join(pasta, 'index.js'), '');
    };
    // Uma pasta por cenário: o Node guarda a resolução em cache pelo caminho, e
    // reaproveitar a pasta faria o segundo cenário ler a resposta do primeiro.
    const instalar = ({ aninhada }: { aninhada: boolean }) => {
      const raiz = mkdtempSync(path.join(tmpdir(), 'scheduler-d1256-'));
      temporarias.push(raiz);
      writeFileSync(path.join(raiz, 'package.json'), '{}');
      const modulos = path.join(raiz, 'node_modules');
      pacote(path.join(modulos, 'scheduler'), 'scheduler', '0.28.0');
      pacote(path.join(modulos, 'react-dom'), 'react-dom', '19.4.0');
      if (aninhada) {
        pacote(path.join(modulos, 'react-dom', 'node_modules', 'scheduler'), 'scheduler', '0.29.0');
      }
      return raiz;
    };

    it('sem cópia aninhada, as duas resoluções coincidem', () => {
      const { daRaiz, doReactDom } = localizarSchedulers(instalar({ aninhada: false }));
      expect(doReactDom).toBe(daRaiz);
    });

    it('com react-dom/node_modules/scheduler, as resoluções divergem', () => {
      const { daRaiz, doReactDom } = localizarSchedulers(instalar({ aninhada: true }));
      expect(doReactDom).not.toBe(daRaiz);
      expect(doReactDom).toContain(path.join('react-dom', 'node_modules', 'scheduler'));
    });
  });
});
