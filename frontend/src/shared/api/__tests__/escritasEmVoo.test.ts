import { afterEach, describe, expect, it, vi } from 'vitest';
import { criarCliente } from '../client';
import { escritasEmVoo } from '../escritasEmVoo';

// Uma recarga corta a gravação que ainda não chegou ao backend. A conta é feita no cliente da API,
// por onde toda gravação passa: a feita fora do `useMutation` (o "Aprovar os N") também entra.

afterEach(() => vi.unstubAllGlobals());

function segurarFetch() {
  const soltar: { resolver: (r: Response) => void; falhar: (e: Error) => void }[] = [];
  vi.stubGlobal('fetch', () => new Promise<Response>((resolver, falhar) => soltar.push({ resolver, falhar })));
  return soltar;
}
const voltas = () => new Promise((r) => setTimeout(r, 0));
const api = criarCliente('http://localhost:8000');
const aprovar = (corte_id: string) =>
  api.POST('/api/cortes/{corte_id}/aprovar', { params: { path: { corte_id } } }).catch(() => undefined);

describe('as gravações em voo', () => {
  it('conta cada pedido de um lote, até a resposta de cada um', async () => {
    const pedidos = segurarFetch();
    const lote = Promise.all([aprovar('1'), aprovar('2')]);
    await voltas();
    expect(escritasEmVoo()).toBe(2);
    pedidos[0].resolver(new Response('{}'));
    await voltas();
    expect(escritasEmVoo()).toBe(1);
    pedidos[1].falhar(new TypeError('Failed to fetch'));
    await lote;
    expect(escritasEmVoo()).toBe(0);
  });

  it('leitura não conta: a tela lê a fila o tempo todo', async () => {
    const pedidos = segurarFetch();
    const leitura = api.GET('/api/export/fila-global');
    await voltas();
    expect(escritasEmVoo()).toBe(0);
    pedidos[0].resolver(new Response('{}'));
    await leitura;
  });
});
