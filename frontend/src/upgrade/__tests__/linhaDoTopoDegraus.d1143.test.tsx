import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { LinhaDoTopo } from '../LinhaDoTopo';
import type { ScreenAction } from '../ScreenHeader';

// D-1143 (auditoria do PR #407): três garantias da antiga barra superior que o
// teste da D-1137 não trouxe para a linha do topo: a altura mínima, a ação com
// `menu` (o "Mais" das ações raras, D-867) quando a linha aperta e o degrau 2
// tirando o texto do estado (D-877). O SSR não mede; o degrau é simulado.

const medicao = vi.hoisted(() => ({ nivel: 0 }));
vi.mock('../apertoDaBarra', async (importOriginal) => {
  const real = await importOriginal<typeof import('../apertoDaBarra')>();
  return {
    ...real,
    useApertoDaBarra: () => ({ barra: { current: null }, trilha: { current: null }, espacador: { current: null }, nivel: medicao.nivel }),
  };
});

beforeEach(() => {
  medicao.nivel = 0;
});

const linha = (acoes: ScreenAction[] = []) =>
  renderToStaticMarkup(
    <MemoryRouter>
      <LinhaDoTopo
        trilha={[{ texto: 'Biblioteca', to: '/projetos' }, { texto: '#7' }]}
        cabecalho={{ sub: '3 cortes', acoes }}
        estado={{ texto: 'salvo', icone: 'circle-check', cor: 'var(--cc-ok)', bg: 'transparent' }}
      />
    </MemoryRouter>,
  );

/** Os gatilhos de menu da linha, cada um pelo texto à vista. */
const gatilhosDeMenu = (html: string) =>
  [...html.matchAll(/<button[^>]*aria-haspopup="menu"[^>]*>(.*?)<\/button>/gs)].map((m) => m[1].replace(/<[^>]*>/g, ' ').trim());

/** O que o chip do estado mostra, sem o ícone. */
const textoDoEstado = (html: string) => /<span title="salvo"[^>]*>(.*?)<\/span>/s.exec(html)?.[1].replace(/<[^>]*>/g, ' ').trim();

describe('D-1143 · a altura da linha do topo', () => {
  it('a linha tem altura mínima de 54 px: sem ações nem trilha, ela não encolhe', () => {
    const classes = /<header class="([^"]*)"/.exec(linha())?.[1].split(' ') ?? [];
    expect(classes).toContain('min-h-[54px]');
  });
});

describe('D-1143 · a ação com menu quando a linha aperta', () => {
  const MAIS_DA_TELA: ScreenAction = { icone: 'more-horizontal', texto: 'Mais', menu: [{ label: 'Excluir corte' }] };

  it.each([0, 1, 2, 3])('degrau %i: a ação com menu é o gatilho "Mais", não um botão comum', (nivel) => {
    medicao.nivel = nivel;
    expect(gatilhosDeMenu(linha([MAIS_DA_TELA]))).toEqual(['Mais']);
  });

  it('no degrau 3, um menu que já existe segue com o próprio gatilho, fora do "Mais" que junta as simples', () => {
    medicao.nivel = 3;
    const html = linha([
      { icone: 'layout-grid', texto: 'Outras', menu: [{ label: 'Prateleira' }] },
      { icone: 'scissors', texto: 'Gerar bruto' },
      { icone: 'trash', texto: 'Excluir corte' },
    ]);
    expect(gatilhosDeMenu(html)).toEqual(['Outras', 'Mais']);
  });
});

describe('D-1143 · o texto do estado quando a linha aperta', () => {
  it.each([0, 1])('degrau %i: o estado mostra o texto', (nivel) => {
    medicao.nivel = nivel;
    expect(textoDoEstado(linha())).toBe('salvo');
  });

  it.each([2, 3])('degrau %i: o texto some e o estado fica no ícone, com o nome no hover', (nivel) => {
    medicao.nivel = nivel;
    const html = linha();
    expect(textoDoEstado(html)).toBe('');
    expect(html).toMatch(/<span title="salvo"[^>]*><svg/);
  });
});
