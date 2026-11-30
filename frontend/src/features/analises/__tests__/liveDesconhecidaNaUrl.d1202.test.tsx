import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

// D-1202 · Valor que a tela não conhece cai no padrão dela, e isso vale para `?live=`: o link
// de uma live apagada, ou de outro canal (um banco por canal), não pode virar um erro em que
// o "Tentar de novo" nunca funciona.

const h = vi.hoisted(() => ({
  lives: undefined as unknown,
  telemetriaDe: [] as (string | null)[],
  escolhida: 'ainda-nao-desenhou' as string | undefined,
}));

vi.mock('@/components/ui/select', () => ({
  Select: ({ value }: { value?: string }) => {
    h.escolhida = value;
    return null;
  },
}));
vi.mock('../useAnalises', () => ({
  useProjetosAnalises: () => ({ data: h.lives, isLoading: h.lives === undefined, isError: false }),
  // O backend responde 404 para o id que não existe no banco do canal.
  useTelemetriaCortes: (id: string | null) => {
    h.telemetriaDe.push(id);
    return { data: undefined, isLoading: false, isError: id === 'apagada', refetch: vi.fn() };
  },
}));

import { PropostaFinalTab } from '../PropostaFinalTab';

const abrir = (url: string) =>
  renderToStaticMarkup(
    <MemoryRouter initialEntries={[url]}>
      <QueryClientProvider client={new QueryClient()}>
        <PropostaFinalTab />
      </QueryClientProvider>
    </MemoryRouter>,
  );

beforeEach(() => {
  h.lives = [{ id: 'p9', titulo_live: 'Live 9' }];
  h.telemetriaDe = [];
  h.escolhida = 'ainda-nao-desenhou';
});

describe('D-1202 · ?live= que o canal não tem', () => {
  it('cai no padrão: pede para escolher, sem buscar telemetria e sem erro', () => {
    const html = abrir('/analises?live=apagada');
    expect(h.telemetriaDe).toEqual([null]);
    expect(h.escolhida).toBeUndefined();
    expect(html).toContain('Escolha uma live para comparar');
    expect(html).not.toContain('Não foi possível carregar a telemetria');
  });

  it('com o canal sem live nenhuma, também cai no padrão', () => {
    h.lives = [];
    expect(abrir('/analises?live=apagada')).toContain('Escolha uma live para comparar');
    expect(h.telemetriaDe).toEqual([null]);
  });

  it('enquanto a lista não chegou, o link não é descartado', () => {
    h.lives = undefined;
    abrir('/analises?live=p9');
    expect(h.telemetriaDe).toEqual(['p9']);
  });

  it('a live que existe segue escolhida', () => {
    abrir('/analises?live=p9');
    expect(h.telemetriaDe).toEqual(['p9']);
    expect(h.escolhida).toBe('p9');
  });
});
