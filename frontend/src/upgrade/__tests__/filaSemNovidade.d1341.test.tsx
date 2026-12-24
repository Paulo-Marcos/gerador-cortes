import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';

// D-1341: a fila é relida a cada 2 a 5 s, e a leitura idêntica trocava a identidade do
// `cancelJob`: o valor do contexto mudava e a casca e a Pós inteiras renderizavam à toa.

const { filaGlobal, cancelarJob } = vi.hoisted(() => ({ filaGlobal: vi.fn(), cancelarJob: vi.fn() }));
vi.mock('@/shared/filaGlobal/api', () => ({ filaGlobalApi: { filaGlobal, cancelarJob } }));

import { useWorkbenchQueue, WorkbenchQueueProvider } from '@/shared/filaGlobal/useWorkbenchQueue';

let vistos: ReturnType<typeof useWorkbenchQueue>[] = [];
function Sonda() {
  vistos.push(useWorkbenchQueue());
  return null;
}

let montagem: ReturnType<typeof montar> | undefined;
afterEach(async () => {
  await montagem?.limpar();
  vistos = [];
  vi.clearAllMocks();
});

async function abrir() {
  filaGlobal.mockImplementation(async () => ({ jobs: [] }));
  const qc = new QueryClient();
  montagem = montar(
    <QueryClientProvider client={qc}>
      <WorkbenchQueueProvider>
        <Sonda />
      </WorkbenchQueueProvider>
    </QueryClientProvider>,
  );
  await assentar();
  return qc;
}

it('reler a fila sem novidade não renderiza quem a consome', async () => {
  const qc = await abrir();
  const antes = vistos.length;
  for (let i = 0; i < 3; i++) {
    await new Promise((r) => setTimeout(r, 5)); // o carimbo da leitura precisa mudar
    await qc.refetchQueries();
    await assentar();
  }
  expect(filaGlobal).toHaveBeenCalledTimes(4);
  expect(vistos.length).toBe(antes);
});

it('cancelar ainda pede ao backend e relê a fila', async () => {
  await abrir();
  await vistos.at(-1)!.cancelJob('render:c1');
  expect(cancelarJob).toHaveBeenCalledWith('render:c1');
  expect(filaGlobal).toHaveBeenCalledTimes(2);
});
