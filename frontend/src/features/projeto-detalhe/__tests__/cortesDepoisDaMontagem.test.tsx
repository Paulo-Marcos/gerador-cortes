import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

// RN-69: o corte do vídeo montado nasce no fim da montagem, sem análise. Quem acompanha pela
// tela tem de vê-lo aparecer; antes a lista só era relida quando uma análise terminava.

vi.hoisted(() => {
  // O TanStack decide ao ser importado se está num navegador; no servidor ele não relê sozinho.
  (globalThis as Record<string, unknown>).window = globalThis;
});
vi.mock('@/shared/api/realtime', () => ({ assinarProgresso: () => () => undefined }));

import { montar } from '@/features/editor/__tests__/domMinimo';
import { projetosApi } from '@/features/projetos/api';
import { cortesProjetoKey } from '@/shared/chavesDeCache';
import { useProjeto, useProjetoProgressoWS } from '../useProjetoDetalhe';

let limpar: () => Promise<void>;
let cliente: QueryClient;
let status: string;

async function passar(ms: number) {
  for (let andou = 0; andou < ms; andou += 500) {
    await vi.advanceTimersByTimeAsync(500);
    for (let i = 0; i < 4; i++) await new Promise((r) => setImmediate(r));
  }
}

beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date'] });
  status = 'baixando';
  vi.spyOn(projetosApi, 'obterProjeto').mockImplementation(async (id) => ({ id, status }) as never);
  cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  function Sonda() {
    useProjeto('v1');
    useProjetoProgressoWS('v1');
    return null;
  }
  ({ limpar } = montar(<QueryClientProvider client={cliente}><Sonda /></QueryClientProvider>));
  cliente.setQueryData(cortesProjetoKey('v1'), []);
  await passar(500);
});
afterEach(async () => {
  vi.useRealTimers();
  await limpar();
  cliente.clear();
  vi.restoreAllMocks();
});

const relidos = () => cliente.getQueryState(cortesProjetoKey('v1'))?.isInvalidated;

it.each(['baixando', 'transcrevendo'])('de "%s" a pronto, a lista de cortes é relida', async (andando) => {
  status = andando;
  await passar(3_500);
  expect(relidos()).toBe(false);
  status = 'pronto';
  await passar(3_500);
  expect(relidos()).toBe(true);
});
