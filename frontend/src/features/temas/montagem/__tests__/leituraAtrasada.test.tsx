import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { ToastProvider } from '@/components/ui/toaster';
import { MontagemPage } from '../MontagemPage';
import type { ItemDaMontagem, VideoDoTema } from '../montagensApi';

// RN-69: a leitura que sai antes e chega depois não pode desfazer o que a tela já sabe.

vi.hoisted(() => {
  // O TanStack decide ao ser importado se está num navegador; no servidor ele não relê sozinho.
  (globalThis as Record<string, unknown>).window = globalThis;
});
vi.mock('@/lib/apiBase', async (original) => ({
  ...(await original<typeof import('@/lib/apiBase')>()),
  ORIGEM_API: 'http://backend.teste',
}));
vi.mock('@/components/ui/select', () => ({ Select: () => null }));
vi.mock('@/components/ui/modal', () => ({ Modal: () => null }));

const item = (id: string, inicio: number): ItemDaMontagem => ({
  passagem_id: id, inicio_seg: inicio, fim_seg: inicio + 30, fala: `fala ${id}`, titulo_da_live: '', pergunta: '', papel: null,
  url_da_live: 'https://www.youtube.com/watch?v=abcdefghijk', data_da_live: '20261020',
});
const montando: VideoDoTema = {
  projeto_id: 'v1', situacao: 'montando', motivo: '', do_roteiro_atual: true, progresso: 10, passo: '',
};

let itens: ItemDaMontagem[];
let doTema: VideoDoTema | null;
let segurar: boolean;
let soltar: (() => void)[];
let gravou: number;
let tela: ReturnType<typeof montarComElementos>;

const json = (corpo: unknown) =>
  new Response(JSON.stringify(corpo), { headers: { 'Content-Type': 'application/json' } });

async function backend(req: Request): Promise<Response> {
  const { pathname } = new URL(req.url);
  if (req.method === 'POST') {
    doTema = montando;
    segurar = true;
    return json({ projeto_id: 'v1', ja_existia: false });
  }
  if (req.method === 'PUT') {
    const corpo = (await req.json()) as { itens: { passagem_id: string }[] };
    itens = corpo.itens.map((e) => itens.find((i) => i.passagem_id === e.passagem_id)!);
    doTema = doTema && { ...doTema, do_roteiro_atual: false };
    gravou += 1;
  }
  if (!pathname.startsWith('/api/montagens/')) return json({ passagens: [], montagens: [], espaco_dos_videos_mb: 0 });
  // A resposta é a do instante do pedido, mesmo que só chegue depois.
  const lida = json({
    tema_id: 't1', tema: 'Platão', itens, sem_video: [], video: doTema, outro_layout: [], espaco_preciso: 1, falta_espaco: false,
  });
  if (req.method === 'GET' && segurar) await new Promise<void>((pronto) => soltar.push(pronto));
  return lida;
}

const esperar = async (ms = 0) => {
  await assentar();
  if (ms) await new Promise((r) => setTimeout(r, ms));
  await assentar();
};
async function abrir() {
  tela = montarComElementos(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider>
        <RouterProvider
          router={createMemoryRouter([{ path: '/temas/:temaId/montagem', element: <MontagemPage /> }], {
            initialEntries: ['/temas/t1/montagem'],
          })}
        />
      </ToastProvider>
    </QueryClientProvider>,
  );
  await esperar();
}

beforeEach(() => {
  itens = [item('um', 60), item('dois', 120)];
  doTema = null;
  segurar = false;
  soltar = [];
  gravou = 0;
  vi.stubGlobal('fetch', backend);
  vi.stubGlobal('addEventListener', vi.fn());
  vi.stubGlobal('removeEventListener', vi.fn());
});
afterEach(async () => {
  soltar.forEach((s) => s());
  await tela?.limpar();
  vi.unstubAllGlobals();
});

it('a leitura pedida antes de gravar não traz de volta o roteiro velho', { timeout: 15_000 }, async () => {
  doTema = montando;
  await abrir();
  segurar = true;
  await vi.waitFor(() => expect(soltar.length).toBeGreaterThan(0), { timeout: 5_000 });

  const [descer] = tela.achar((n) => n.nodeName === 'BUTTON' && /^Descer/.test(String(n.props['aria-label'])));
  await tela.disparar(descer, 'onClick');
  await vi.waitFor(() => expect(gravou).toBe(1), { timeout: 5_000 });
  await esperar();
  expect(tela.texto()).toContain('O roteiro mudou desde o último vídeo.');

  soltar.forEach((s) => s());
  await esperar(50);
  expect(tela.texto()).toContain('O roteiro mudou desde o último vídeo.');
});

it('o botão só volta quando a tela já sabe que a montagem começou', async () => {
  await abrir();
  await tela.disparar(tela.botao('Gerar vídeo'), 'onClick');
  await esperar(50);
  expect(soltar.length).toBeGreaterThan(0);
  expect(tela.texto()).toContain('Começando…');
  expect(tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent.trim() === 'Gerar vídeo')).toEqual([]);

  segurar = false;
  soltar.forEach((s) => s());
  await esperar(50);
  expect(tela.texto()).toContain('Montando o vídeo… 10%');
});
