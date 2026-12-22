import { environmentManager } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';

// RN-54: enquanto o lote corre, os itens dele ficam fora da lista. Quando ele termina com a
// gaveta aberta, a lista precisa ser pedida de novo, sem o operador fechar e reabrir.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = { terminou: false, leiturasDaLista: 0 };
  globalThis.fetch = (async (pedido: Request) => {
    const rota = new URL(pedido.url).pathname.replace('/api/shorts/lote', '');
    if (rota === '') {
      const lote = { lote_id: 'atual', criado_em: '2026-12-22T12:00:00', terminou: estado.terminou, cancelado: false, raias: [] };
      return new Response(JSON.stringify({ lote }));
    }
    if (rota === '/pendencias') {
      estado.leiturasDaLista += 1;
      return new Response('{"prazo_dias":14,"vivas":[],"fora":[]}');
    }
    return new Promise<Response>(() => {});
  }) as typeof fetch;
  return estado;
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/shared/filaGlobal/usePausaDaFila', () => ({
  usePausaDaFila: () => ({ pausada: false, mudando: false, alternar: () => undefined }),
}));
vi.mock('@/shared/filaGlobal/useWorkbenchQueue', async (original) => ({
  ...(await original<typeof import('@/shared/filaGlobal/useWorkbenchQueue')>()),
  useWorkbenchQueue: () => ({ jobs: [], grupos: [], falha: null, tentarDeNovo: () => undefined }),
}));

import { GavetaDaFila } from '../GavetaDaFila';

let tela: Tela;
afterEach(async () => {
  await tela.limpar();
  vi.useRealTimers();
  environmentManager.setIsServer(() => true);
});

it('o lote que termina com a gaveta aberta faz a lista ser pedida de novo', async () => {
  // Sem `window`, o TanStack se julga no servidor e desliga a consulta periódica.
  environmentManager.setIsServer(() => false);
  // Só o intervalo é de mentira: é ele que relê o lote de dois em dois segundos.
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
  const passarUmaConsulta = async () => {
    vi.advanceTimersByTime(2000);
    await assentar();
    await assentar();
  };
  tela = await montarDialogo(
    <GavetaDaFila aberta aoFechar={() => undefined} aoAbrirTelaCheia={() => undefined} />,
    clienteSemRede(),
  );
  await assentar();
  await passarUmaConsulta();
  const comOLoteCorrendo = h.leiturasDaLista;

  await passarUmaConsulta();
  expect(h.leiturasDaLista).toBe(comOLoteCorrendo);

  h.terminou = true;
  await passarUmaConsulta();
  expect(h.leiturasDaLista).toBe(comOLoteCorrendo + 1);
});
