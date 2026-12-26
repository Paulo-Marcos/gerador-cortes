import { type QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

vi.hoisted(() => {
  // O TanStack decide ao ser importado se está num navegador; no servidor ele não relê sozinho.
  (globalThis as Record<string, unknown>).window = globalThis;
  // O Remotion ouve o `window` ao ser importado; o deste teste é o `globalThis`, sem eventos.
  (globalThis as Record<string, unknown>).addEventListener = () => undefined;
});

import { montar } from '@/features/editor/__tests__/domMinimo';
import { projetosApi } from '@/features/projetos/api';
import { criarClienteDeDados } from '@/lib/clienteDeDados';
import { ErroDaApi } from '@/shared/api';
import { projetoKey } from '@/shared/chavesDeCache';
import type { Projeto } from '@/types/models';
import { SoLiveQueExiste } from '../SoOQueExiste';

// A live analisa e é removida em outra aba. O último estado lido segue "analisando", e a tela
// relia a cada 3 s: cada releitura zera a falha, e "Live não encontrada" piscava com a tela antiga.

const analisando = { id: 'p1', status: 'analisando' } as Projeto;
const removida = new ErroDaApi(404, '{"detail":"Projeto não encontrado"}', 'Not Found');

let vistas: string[];
let limpar: () => Promise<void>;
let cliente: QueryClient;
const obter = vi.spyOn(projetosApi, 'obterProjeto');

vi.mock('@/components/ui/estado-de-erro', () => ({
  EstadoDeErro: ({ titulo }: { titulo: string }) => {
    vistas.push(titulo);
    return null;
  },
}));
vi.mock('../UpgradeChrome', async (original) => ({
  ...(await original<typeof import('../UpgradeChrome')>()),
  useDefinirChrome: () => {},
}));

/** Com a demora da rede: é nela que a tela antiga aparecia. */
const responder = async (resposta: Projeto | Error) => {
  await new Promise((r) => setTimeout(r, 100));
  if (resposta instanceof Error) throw resposta;
  return resposta;
};

function TelaDaLive() {
  vistas.push('a tela da live');
  return null;
}
/** O relógio é falso; o React agenda pelo `setImmediate` de verdade, e precisa de vez no meio. */
async function passar(ms: number) {
  for (let andou = 0; andou < ms; andou += 100) {
    await vi.advanceTimersByTimeAsync(100);
    for (let i = 0; i < 4; i++) await new Promise((r) => setImmediate(r));
  }
}

beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date'] });
  vistas = [];
  obter.mockReset().mockImplementation(() => responder(analisando));
  cliente = criarClienteDeDados();
  ({ limpar } = montar(
    <QueryClientProvider client={cliente}>
      <MemoryRouter initialEntries={['/projetos/p1']}>
        <Routes>
          <Route path="/projetos/:id" element={<SoLiveQueExiste />}>
            <Route index element={<TelaDaLive />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  ));
  await passar(200);
});
afterEach(async () => {
  vi.useRealTimers();
  await limpar();
  cliente.clear();
});

/** A releitura encontra a live removida, e as novas tentativas dela se esgotam. */
async function remover() {
  obter.mockImplementation(() => responder(removida));
  await passar(30_000);
  vistas = [];
  obter.mockClear();
}

it('enquanto a live existe e analisa, continua relendo', async () => {
  obter.mockClear();
  await passar(10_000);
  expect(obter.mock.calls.length).toBeGreaterThanOrEqual(3);
  expect(vistas.at(-1)).toBe('a tela da live');
});

it('no 404 para de reler e fica em "Live não encontrada"', async () => {
  obter.mockImplementation(() => responder(removida));
  await passar(3_300);
  expect(vistas.at(-1)).toBe('Live não encontrada');

  await remover();
  await passar(60_000);
  expect(obter).not.toHaveBeenCalled();
  expect(vistas).not.toContain('a tela da live');
});

it('outra ação que manda reler a live não faz a tela antiga piscar', async () => {
  await remover();
  void cliente.invalidateQueries({ queryKey: projetoKey('p1') });
  await passar(10_000);
  expect(obter).toHaveBeenCalled();
  expect(vistas).not.toContain('a tela da live');
});

it('uma falha que não é 404 não para a releitura: a live pode estar lá', async () => {
  obter.mockImplementation(() => responder(new ErroDaApi(500, '', 'Erro')));
  await passar(30_000);
  obter.mockClear();
  obter.mockImplementation(() => responder(analisando));
  await passar(10_000);
  expect(obter).toHaveBeenCalled();
  expect(vistas).not.toContain('Live não encontrada');
});
