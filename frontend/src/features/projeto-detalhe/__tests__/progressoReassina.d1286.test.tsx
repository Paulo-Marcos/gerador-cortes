import { createRoot, type Root } from 'react-dom/client';
import { QueryClient, QueryClientProvider, useMutation, type UseMutationResult } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// D-1286 (RN-49): o backend fecha o canal de progresso quando nada roda. A transcrição
// no computador começa num pedido desta tela (o "Refazer transcrição", os trechos de
// todos); sem reassinar quando ele termina, a barra "Transcrevendo" nunca aparecia.
// Como em `useQuadroDeFundo.d1157.test.tsx`, roda o React DOM de verdade.

const assinarProgresso = vi.hoisted(() => vi.fn(() => () => undefined));
vi.mock('@/shared/api/realtime', () => ({ assinarProgresso }));

import { pedidosQueTranscrevemKey, useProjetoProgressoWS } from '../useProjetoDetalhe';

const vazio = () => ({
  nodeType: 1,
  nodeName: 'DIV',
  tagName: 'DIV',
  namespaceURI: 'http://www.w3.org/1999/xhtml',
  childNodes: [],
  firstChild: null,
  addEventListener() {},
  removeEventListener() {},
});

const global = globalThis as Record<string, unknown>;
let raiz: Root;
let pedido: UseMutationResult<unknown, Error, void> | null;
let soltar: () => void;

const assentar = async () => {
  for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
};

function Sonda({ chave }: { chave: readonly unknown[] }) {
  useProjetoProgressoWS('p1');
  pedido = useMutation({
    mutationKey: chave,
    mutationFn: () =>
      new Promise((resolver) => {
        soltar = () => resolver(undefined);
      }),
  });
  return null;
}

async function montar(chave: readonly unknown[]) {
  const qc = new QueryClient();
  raiz.render(
    <QueryClientProvider client={qc}>
      <Sonda chave={chave} />
    </QueryClientProvider>,
  );
  await assentar();
}

beforeEach(() => {
  assinarProgresso.mockClear();
  pedido = null;
  global.window = globalThis;
  global.document = vazio();
  global.HTMLIFrameElement = class {};
  global.IS_REACT_ACT_ENVIRONMENT = false;
  raiz = createRoot({ ...vazio(), ownerDocument: global.document } as unknown as HTMLElement);
});

afterEach(async () => {
  raiz.unmount();
  await assentar();
});

describe('useProjetoProgressoWS reassina depois de um pedido que transcreve', () => {
  it('assina de novo quando o pedido termina', async () => {
    await montar(pedidosQueTranscrevemKey('p1'));
    expect(assinarProgresso).toHaveBeenCalledTimes(1);

    pedido?.mutate();
    await assentar();
    const durante = assinarProgresso.mock.calls.length;
    soltar();
    await assentar();

    expect(assinarProgresso.mock.calls.length).toBeGreaterThan(durante);
    expect(assinarProgresso).toHaveBeenLastCalledWith('p1', expect.anything());
  });

  it('controle: um pedido qualquer da tela não refaz a assinatura', async () => {
    await montar(['projeto', 'p1', 'outro-pedido']);

    pedido?.mutate();
    await assentar();
    soltar();
    await assentar();

    expect(assinarProgresso).toHaveBeenCalledTimes(1);
  });
});
