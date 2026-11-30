import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { FireComBruto } from '../shortsApi';

// D-1202 (DIRECAO §8.2) · Lista de Shorts: o chip mora em `?filtro=` e a busca em `?busca=`.

type DoChip = { pressionado?: boolean; onClick?: () => void; children?: ReactNode };
type DaBusca = { value: string; aoMudar: (texto: string) => void };

const h = vi.hoisted(() => ({
  url: '',
  gravacoes: [] as [string, unknown][],
  chips: [] as unknown[],
  busca: null as unknown,
  limpar: null as null | (() => void),
  fires: [] as unknown[],
}));

vi.mock('react-router-dom', async (original) => ({
  ...(await original<typeof import('react-router-dom')>()),
  useSearchParams: () => [
    new URLSearchParams(h.url),
    (proximo: URLSearchParams, opcoes: unknown) => h.gravacoes.push([proximo.toString(), opcoes]),
  ],
}));
vi.mock('@/components/ui/chip', () => ({
  Chip: (props: DoChip) => {
    h.chips.push(props);
    return <button aria-pressed={props.pressionado}>{props.children}</button>;
  },
}));
vi.mock('@/components/ui/busca', () => ({
  Busca: (props: DaBusca) => {
    h.busca = props;
    return <input defaultValue={props.value} />;
  },
}));
vi.mock('@/components/ui/estado-vazio', () => ({
  EstadoCarregando: () => null,
  EstadoVazio: ({ titulo, aoAgir }: { titulo: string; aoAgir?: () => void }) => {
    h.limpar = aoAgir ?? null;
    return <p>{titulo}</p>;
  },
}));
vi.mock('../FaixaDaLive', () => ({ FaixaDaLive: () => null }));
vi.mock('../LinhaDoFire', () => ({
  COLUNAS_DOS_FIRES: '',
  LinhaDoFire: ({ fire }: { fire: FireComBruto }) => <p>{fire.titulo}</p>,
}));
vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));
vi.mock('../useFires', async (original) => ({
  ...(await original<typeof import('../useFires')>()),
  useFires: () => ({ data: { fires: h.fires }, isLoading: false, isError: false, refetch: vi.fn() }),
  useAndamentoDasLives: () => ({ data: undefined }),
}));

import ShortsPage from '../ShortsPage';

const fire = (corte_id: string, titulo: string, renderizado: number) => ({
  corte_id,
  numero: 1,
  titulo,
  projeto_id: 'p1',
  projeto_titulo: 'Live de terça',
  tema_central: '',
  tem_bruto: true,
  finalizado_em: null,
  tem_edicao: false,
  shorts: { total: 1, sugerido: 1 - renderizado, aprovado: 0, rejeitado: 0, renderizado },
});

function abrir(url: string) {
  h.url = url;
  h.chips = [];
  h.busca = null;
  h.limpar = null;
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <ShortsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const chip = (rotulo: string) => (h.chips as DoChip[]).find((c) => c.children === rotulo)!;
const pressionados = () => (h.chips as DoChip[]).filter((c) => c.pressionado).map((c) => c.children);
const aBusca = () => h.busca as DaBusca;

beforeEach(() => {
  h.gravacoes = [];
  h.fires = [fire('a', 'O pronto do pix', 1), fire('b', 'O que ninguém abriu', 0)];
});

describe('D-1202 · os filtros da lista de Shorts na URL', () => {
  it('sem parâmetro: "Todos" ligado, busca vazia e a lista inteira', () => {
    const html = abrir('');
    expect(pressionados()).toEqual(['Todos']);
    expect(aBusca().value).toBe('');
    expect(html).toContain('O pronto do pix');
    expect(html).toContain('O que ninguém abriu');
  });

  it('o link colado abre com o chip ligado e a lista já recortada', () => {
    const html = abrir('filtro=prontos');
    expect(pressionados()).toEqual(['Tem pronto']);
    expect(html).toContain('O pronto do pix');
    expect(html).not.toContain('O que ninguém abriu');
  });

  it('o link colado abre com a busca preenchida e aplicada', () => {
    const html = abrir('busca=ningu%C3%A9m');
    expect(aBusca().value).toBe('ninguém');
    expect(html).toContain('O que ninguém abriu');
    expect(html).not.toContain('O pronto do pix');
  });

  it('filtro que não existe cai em "Todos"', () => {
    abrir('filtro=inventado');
    expect(pressionados()).toEqual(['Todos']);
  });

  it('clicar num chip é passo do histórico; "Todos" tira o parâmetro e a busca fica', () => {
    abrir('');
    chip('Tem pronto').onClick?.();
    abrir('filtro=prontos&busca=pix');
    chip('Todos').onClick?.();
    expect(h.gravacoes).toEqual([
      ['filtro=prontos', { replace: false, flushSync: false }],
      ['busca=pix', { replace: false, flushSync: false }],
    ]);
  });

  it('digitar troca a URL no lugar, na hora, sem encher o histórico', () => {
    abrir('filtro=prontos');
    aBusca().aoMudar('pi');
    expect(h.gravacoes).toEqual([['filtro=prontos&busca=pi', { replace: true, flushSync: true }]]);
  });

  it('"Ver todos de novo" tira o filtro e a busca de uma vez', () => {
    abrir('filtro=prontos&busca=nada-casa-com-isto');
    h.limpar?.();
    expect(h.gravacoes.map(([url]) => url)).toEqual(['']);
  });
});
