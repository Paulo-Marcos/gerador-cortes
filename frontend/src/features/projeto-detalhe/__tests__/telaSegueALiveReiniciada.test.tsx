import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// O "Reiniciar" na tela da live: ela tem de acompanhar a live até o fim do que ele disparou.
// Antes relia o projeto uma vez só e ficava em "Preparando a live…" ou "Analisando a live" até
// o F5, com a live já pronta ou já em erro de novo. Aqui o servidor é uma sequência de leituras.

const h = vi.hoisted(() => {
  // O TanStack decide ao ser importado se está num navegador; no servidor ele não relê sozinho.
  (globalThis as Record<string, unknown>).window = globalThis;
  // O Remotion ouve o `window` ao ser importado; o deste teste é o `globalThis`, sem eventos.
  (globalThis as Record<string, unknown>).addEventListener = () => undefined;
  return { assinar: vi.fn(() => () => undefined) };
});
vi.mock('@/shared/api/realtime', () => ({ assinarProgresso: h.assinar }));

import { montar } from '@/features/editor/__tests__/domMinimo';
import { projetosApi } from '@/features/projetos/api';
import { useReiniciarLive } from '@/features/projetos/useProjetos';
import { cortesProjetoKey } from '@/shared/chavesDeCache';
import { useProjeto, useProjetoProgressoWS } from '../useProjetoDetalhe';

let limpar: () => Promise<void>;
let cliente: QueryClient;
let servidor: string[];
let vistos: (string | undefined)[];
let reiniciar: (id: string) => void;

/** O relógio é falso; o React agenda pelo `setImmediate` de verdade, e precisa de vez no meio. */
async function passar(ms: number) {
  for (let andou = 0; andou < ms; andou += 500) {
    await vi.advanceTimersByTimeAsync(Math.min(500, ms - andou));
    for (let i = 0; i < 4; i++) await new Promise((r) => setImmediate(r));
  }
}

beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date'] });
  h.assinar.mockClear();
  servidor = ['erro'];
  vistos = [];
  // Cada leitura consome um status; o último fica.
  vi.spyOn(projetosApi, 'obterProjeto').mockImplementation(async (id) => {
    const status = servidor.length > 1 ? servidor.shift() : servidor[0];
    return { id, status, erro_msg: status === 'erro' ? 'segunda falha' : '' } as never;
  });
  cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  function Sonda() {
    const status = useProjeto('p1').data?.status;
    useProjetoProgressoWS('p1');
    reiniciar = useReiniciarLive('p1').mutate;
    if (vistos.at(-1) !== status) vistos.push(status);
    return null;
  }
  ({ limpar } = montar(<QueryClientProvider client={cliente}><Sonda /></QueryClientProvider>));
  await passar(50);
});

afterEach(async () => {
  vi.useRealTimers();
  await limpar();
  cliente.clear();
  vi.restoreAllMocks();
});

async function retomar(etapa: 'baixar' | 'transcrever' | 'analisar', leituras: string[]) {
  // Com a demora da rede: é ela que deixa a tela ver o pedido começar e terminar.
  vi.spyOn(projetosApi, 'reiniciarLive').mockImplementation(async () => {
    await new Promise((r) => setTimeout(r, 1_000));
    return { projeto_id: 'p1', etapa, message: 'ok' } as never;
  });
  servidor = leituras;
  vistos = ['erro'];
  reiniciar('p1');
  await passar(30_000);
}

describe('a tela da live depois do Reiniciar', () => {
  it('pelo download, chega sozinha a pronta', async () => {
    await retomar('baixar', ['pendente', 'baixando', 'transcrevendo', 'pronto']);
    expect(vistos).toEqual(['erro', 'pendente', 'baixando', 'transcrevendo', 'pronto']);
  });

  it('pelo download, reassina o progresso quando ele começa: a barra aparece', async () => {
    await retomar('baixar', ['pendente', 'pendente']);
    const antes = h.assinar.mock.calls.length;
    servidor = ['baixando'];
    await passar(3_100);
    expect(h.assinar.mock.calls.length).toBeGreaterThan(antes);
  });

  it('pela transcrição, reassina o progresso: a barra aparece com a live ainda em erro', async () => {
    const antes = h.assinar.mock.calls.length;
    await retomar('transcrever', ['erro']);
    expect(h.assinar.mock.calls.length).toBeGreaterThan(antes);
  });

  it('pela análise que falha de novo, chega sozinha ao erro, com o motivo novo', async () => {
    await retomar('analisar', ['analisando', 'analisando', 'erro']);
    expect(vistos).toEqual(['erro', 'analisando', 'erro']);
    expect(cliente.getQueryData(['projeto', 'p1'])).toMatchObject({ erro_msg: 'segunda falha' });
  });

  it('pela análise, a passagem por "pronto" não vira convite a analisar outra vez', async () => {
    // Antes de a IA começar e entre o fim e a falha, o banco diz `pronto`.
    await retomar('analisar', ['pronto', 'analisando', 'pronto', 'erro']);
    expect(vistos).toEqual(['erro', 'analisando', 'erro']);
  });

  it('se a live fica mesmo em "pronto", a tela aceita e para de reler', async () => {
    await retomar('analisar', ['pronto']);
    expect(vistos).toEqual(['erro', 'analisando', 'pronto']);
    const lidas = vi.mocked(projetosApi.obterProjeto).mock.calls.length;
    await passar(30_000);
    expect(vi.mocked(projetosApi.obterProjeto).mock.calls.length).toBe(lidas);
  });

  it('terminada a análise, a lista de cortes é relida', async () => {
    cliente.setQueryData(cortesProjetoKey('p1'), []);
    await retomar('analisar', ['analisando', 'analisado']);
    expect(vistos.at(-1)).toBe('analisado');
    expect(cliente.getQueryState(cortesProjetoKey('p1'))?.isInvalidated).toBe(true);
  });

  it('a live parada não é relida, e os cortes também não', async () => {
    cliente.setQueryData(cortesProjetoKey('p1'), []);
    const lidas = vi.mocked(projetosApi.obterProjeto).mock.calls.length;
    await passar(30_000);
    expect(vi.mocked(projetosApi.obterProjeto).mock.calls.length).toBe(lidas);
    expect(cliente.getQueryState(cortesProjetoKey('p1'))?.isInvalidated).toBe(false);
  });
});
