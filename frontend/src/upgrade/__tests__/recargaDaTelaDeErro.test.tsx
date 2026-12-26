import { MutationObserver, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { ToastProvider } from '@/components/ui/toaster';
import { criarCliente } from '@/shared/api';
import { ErroDaPagina } from '../TelaDeErro';

// A tela montada de verdade: a regra da recarga está em `falhaDaPagina.test.ts`; aqui, a ligação
// dela com os pedidos em voo, com o botão e com a troca de página.

const recarregar = vi.fn();
let servida: () => Promise<Response>;
let gravar: () => void;
let montada: ReturnType<typeof montarComElementos> | null;

const pagina = (entrada: string) => new Response(`<script type="module" crossorigin src="/assets/${entrada}.js"></script>`);

beforeEach(() => {
  recarregar.mockClear();
  montada = null;
  servida = async () => pagina('index-nova');
  vi.stubGlobal('location', { reload: recarregar, href: 'http://localhost:4300/temas' });
  const guardado: Record<string, string> = {};
  vi.stubGlobal('sessionStorage', {
    getItem: (c: string) => guardado[c] ?? null,
    setItem: (c: string, v: string) => void (guardado[c] = v),
  });
  // A página de entrada responde; a gravação fica no ar até `gravar`.
  vi.stubGlobal('fetch', (pedido: unknown) =>
    pedido === '/' ? servida() : new Promise<Response>((r) => (gravar = () => r(new Response('{}')))),
  );
});
afterEach(async () => {
  await montada?.limpar();
  vi.unstubAllGlobals();
});

function PaginaQueNaoCarrega({ nome }: { nome: string }): never {
  throw new TypeError(`Failed to fetch dynamically imported module: http://localhost:4300/assets/${nome}.js`);
}

async function abrir(cliente = new QueryClient()) {
  vi.spyOn(console, 'error').mockImplementation(() => undefined);
  const rotas = createMemoryRouter(
    [{ errorElement: <ErroDaPagina />, children: [
      { path: '/temas', element: <PaginaQueNaoCarrega nome="TemasPage" /> },
      { path: '/shorts', element: <PaginaQueNaoCarrega nome="ShortsPage" /> },
    ] }],
    { initialEntries: ['/temas'] },
  );
  const tela = montarComElementos(
    <QueryClientProvider client={cliente}>
      <ToastProvider>
        <RouterProvider router={rotas} />
      </ToastProvider>
    </QueryClientProvider>,
  );
  montada = tela;
  (globalThis.document as unknown as Record<string, unknown>).querySelector = () => ({
    getAttribute: () => '/assets/index-velha.js',
  });
  await assentar();
  return { rotas, texto: tela.texto, clicar: () => tela.disparar(tela.botao('Recarregar'), 'onClick') };
}

describe('a tela de erro e a recarga', () => {
  it('sem nada em voo, recarrega sozinha uma vez', async () => {
    await abrir();
    expect(recarregar).toHaveBeenCalledTimes(1);
  });

  it('com uma gravação do `useMutation` em voo, avisa e não recarrega', async () => {
    const cliente = new QueryClient();
    void new MutationObserver(cliente, { mutationFn: () => new Promise(() => undefined) }).mutate();
    const { texto } = await abrir(cliente);
    expect(recarregar).not.toHaveBeenCalled();
    expect(texto()).toContain('em andamento');
  });

  it('com uma gravação feita fora do `useMutation` (o lote de aprovação), também', async () => {
    const lote = criarCliente('http://localhost:8000').POST('/api/cortes/{corte_id}/aprovar', { params: { path: { corte_id: '1' } } });
    await assentar();
    const { texto } = await abrir();
    expect(recarregar).not.toHaveBeenCalled();
    expect(texto()).toContain('em andamento');
    gravar();
    await lote;
    await assentar();
    expect(texto()).not.toContain('em andamento');
  });

  it('o botão, com o app parado, fica na tela e diz o que houve; quando ele volta, recarrega', async () => {
    servida = async () => pagina('index-velha');
    const { texto, clicar } = await abrir();
    expect(texto()).toContain('Esta página não carregou');
    servida = async () => Promise.reject(new TypeError('Failed to fetch'));
    await clicar();
    expect(recarregar).not.toHaveBeenCalled();
    expect(texto()).toContain('O app não está respondendo');
    servida = async () => pagina('index-velha');
    await clicar();
    expect(recarregar).toHaveBeenCalledTimes(1);
  });

  it('ir para outra página que também falha lê a causa de novo', async () => {
    servida = async () => Promise.reject(new TypeError('Failed to fetch'));
    const { rotas, texto } = await abrir();
    expect(texto()).toContain('O app não está respondendo');
    let responder: (r: Response) => void = () => undefined;
    servida = () => new Promise((r) => (responder = r));
    await rotas.navigate('/shorts');
    await assentar();
    expect(texto()).toContain('Abrindo a página');
    responder(pagina('index-velha'));
    await assentar();
    expect(texto()).toContain('Esta página não carregou');
  });
});
