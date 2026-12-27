import { environmentManager, focusManager, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '../../__tests__/domMinimo';
import { montarComFoco } from '../../__tests__/domComFoco';
import type { AvaliacaoBruto } from '../api/avaliacaoBruto';
import { NotaDoBruto } from '../NotaDoBruto';
import { esperarNotaNova } from '../useAvaliacaoBruto';

// D-1344: a nota nova chega sozinha. Ninguém avisa a tela de que a IA terminou: é ela que relê.

const h = vi.hoisted(() => ({ resposta: null as unknown, leituras: 0 }));
vi.mock('../api/avaliacaoBruto', () => ({
  avaliacaoBrutoApi: { obter: async () => (h.leituras++, h.resposta) },
}));
vi.mock('../AvaliacaoBrutoPanel', () => ({ AvaliacaoBrutoPanel: () => null }));

const nota = (n: number, do_bruto_atual: boolean) => ({ id: `n${n}`, nota: n, do_bruto_atual }) as AvaliacaoBruto;

let tela: ReturnType<typeof montarComFoco>;
let qc: QueryClient;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
  environmentManager.setIsServer(() => false);
  focusManager.setFocused(true);
  h.leituras = 0;
});
afterEach(async () => {
  await tela.limpar();
  qc.clear();
  focusManager.setFocused(undefined);
  environmentManager.setIsServer(() => typeof window === 'undefined');
  vi.useRealTimers();
});

async function abrir(primeira: AvaliacaoBruto | null) {
  h.resposta = primeira;
  qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  tela = montarComFoco(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <NotaDoBruto projetoId="p1" corteId="c1" brutoPronto />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await assentar();
}
const passar = async (ms: number) => {
  vi.advanceTimersByTime(ms);
  await assentar();
};
const texto = () => tela.documento.body.textContent;
const estrelas = (n: number) =>
  tela.documento.body.achar((no) => no.getAttribute('aria-label') === `Nota ${n} de 5`);

describe('D-1344 · a tela relê até a nota do bruto novo chegar', () => {
  it('troca "Avaliando…" pela nota nova sem ninguém clicar, e para de reler', async () => {
    await abrir(nota(2, true));
    h.resposta = nota(2, false);
    esperarNotaNova(qc, 'c1');
    await assentar();
    await passar(5_000);
    expect(texto()).toBe('Avaliando…');

    h.resposta = nota(4, true);
    await passar(5_000);
    expect(estrelas(4)).not.toBeNull();

    const lidas = h.leituras;
    await passar(30_000);
    expect(h.leituras).toBe(lidas);
  });

  it('a nota que chegou antes de a tela saber do bruto não fica presa em "Avaliando…"', async () => {
    await abrir(nota(4, true));
    await new Promise((r) => setTimeout(r, 5));
    esperarNotaNova(qc, 'c1');
    await assentar();
    expect(texto()).toBe('Avaliando…');

    await passar(5_000);
    expect(estrelas(4)).not.toBeNull();
  });

  it('sem bruto novo, não relê', async () => {
    await abrir(nota(4, true));
    await passar(30_000);
    expect(h.leituras).toBe(1);
  });
});
