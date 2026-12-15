import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { SegmentedProps } from '@/components/ui/segmented';

// D-1217 (DIRECAO §3.2 e §9): tudo que se aperta é pílula, e a forma vem do componente.
// O seletor de tema era feito à mão, com trilho de campo e itens de etiqueta.

const RAIO_DE_CAIXA = /rounded-(campo|etiqueta|ladrilho)/;

// Junta os nós de texto; apagar tags com `replace` o CodeQL acusa como saneamento.
const textoDe = (marcacao: string) => [...marcacao.matchAll(/>([^<]+)</g)].map((m) => m[1]).join('');

const abertura = (elemento: string) => elemento.slice(0, elemento.indexOf('>') + 1);

function janela(gravado: string | null, setItem: (chave: string, valor: string) => void = () => {}) {
  vi.stubGlobal('window', {
    localStorage: { getItem: (k: string) => (k === 'upgrade-theme' ? gravado : null), setItem },
    matchMedia: () => ({ matches: true, addEventListener: () => {} }),
    addEventListener: () => {},
    removeEventListener: () => {},
  });
  vi.resetModules();
}

async function aparencia() {
  const { AparenciaDaCasca } = await import('../AparenciaDaCasca');
  return renderToStaticMarkup(createElement(AparenciaDaCasca));
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.doUnmock('@/components/ui/segmented');
  vi.resetModules();
});

describe('Aparência: o seletor de tema é o Segmented da Sala', () => {
  const opcoes = (marcacao: string) =>
    (marcacao.match(/<button\b[\s\S]*?<\/button>/g) ?? []).filter((b) => b.includes('role="radio"'));

  it('é um grupo nomeado "Tema" com Ardósia, Névoa, Cinza 18% e Auto, e a escolha salva marcada', async () => {
    janela('light');
    const marcacao = await aparencia();
    expect(marcacao).toMatch(/<div [^>]*role="(radiogroup|group)"[^>]*aria-label="Tema"/);
    expect(opcoes(marcacao).map(textoDe)).toEqual(['Ardósia', 'Névoa', 'Cinza 18%', 'Auto']);
    expect(opcoes(marcacao).map((b) => /aria-checked="(true|false)"/.exec(b)?.[1])).toEqual([
      'false',
      'true',
      'false',
      'false',
    ]);
  });

  it('trilho e opções são pílula, sem canto de caixa', async () => {
    janela(null);
    const marcacao = await aparencia();
    const trilho = /<div [^>]*role="(?:radiogroup|group)"[^>]*aria-label="Tema"[^>]*>/.exec(marcacao)?.[0];
    expect(opcoes(marcacao)).toHaveLength(4);
    for (const pedaco of [trilho ?? '', ...opcoes(marcacao).map(abertura)]) {
      expect(pedaco).toContain('rounded-pilula');
      expect(pedaco).not.toMatch(RAIO_DE_CAIXA);
    }
  });

  it('cada opção continua com o ícone dela, e só a escolhida leva o visto', async () => {
    janela('auto');
    const botoes = opcoes(await aparencia());
    expect(botoes.map((b) => (b.match(/<svg\b/g) ?? []).length)).toEqual([1, 1, 1, 2]);
    expect(botoes.map((b) => b.includes('data-marca="visto"'))).toEqual([false, false, false, true]);
  });

  it('escolher uma opção continua gravando a preferência', async () => {
    const gravados: Array<[string, string]> = [];
    janela('dark', (chave, valor) => gravados.push([chave, valor]));
    let escolher: SegmentedProps['onValueChange'] | undefined;
    vi.doMock('@/components/ui/segmented', () => ({
      Segmented: (props: SegmentedProps) => {
        escolher = props.onValueChange;
        return null;
      },
    }));
    await aparencia();
    escolher?.('light');
    expect(gravados).toContainEqual(['upgrade-theme', 'light']);
  });
});
