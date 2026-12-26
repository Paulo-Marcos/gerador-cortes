import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { ToastProvider } from '@/components/ui/toaster';
import { MontagemPage } from '../MontagemPage';
import type { ItemDaMontagem, VideoDoTema } from '../montagensApi';

// RN-69: gerar o vídeo a partir do roteiro, pela tela inteira. De mentira, só a rede.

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
const video = (campos: Partial<VideoDoTema> = {}): VideoDoTema => ({
  projeto_id: 'v1', situacao: 'pronto', motivo: '', do_roteiro_atual: true, progresso: 0, passo: '', ...campos,
});

let itens: ItemDaMontagem[];
let semVideo: string[];
let disco: { espaco_preciso: number; falta_espaco: boolean };
let outroLayout: string[];
let doTema: VideoDoTema | null;
let pedidos: string[];
let aoGerar: () => Response;
let tela: ReturnType<typeof montarComElementos>;

const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), { status, headers: { 'Content-Type': 'application/json' } });

async function backend(req: Request): Promise<Response> {
  const { pathname } = new URL(req.url);
  if (req.method === 'PUT') {
    const corpo = (await req.json()) as { itens: { passagem_id: string }[] };
    pedidos.push(`gravar ${corpo.itens.map((i) => i.passagem_id).join(',')}`);
    itens = corpo.itens.map((e) => itens.find((i) => i.passagem_id === e.passagem_id)!);
    if (doTema) doTema = { ...doTema, do_roteiro_atual: false };
  }
  if (req.method === 'POST') {
    pedidos.push(`gerar ${pathname}`);
    return aoGerar();
  }
  if (pathname.startsWith('/api/montagens/'))
    return json({ tema_id: 't1', tema: 'Platão', itens, sem_video: semVideo, video: doTema, ...disco, outro_layout: outroLayout });
  return json({ passagens: [], montagens: [], espaco_dos_videos_mb: 0 });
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
const botoes = () =>
  tela.achar((n) => n.nodeName === 'BUTTON' && /gerar/i.test(n.textContent)).map((n) => n.textContent.trim());
const links = () => tela.achar((n) => n.nodeName === 'A').map((n) => [n.textContent.trim(), n.props.href]);
const clicar = async (no: ReturnType<typeof tela.botao>) => {
  await tela.disparar(no, 'onClick');
  await esperar();
};

beforeEach(() => {
  itens = [item('um', 60), item('dois', 120)];
  semVideo = [];
  disco = { espaco_preciso: 2_375_000_000, falta_espaco: false };
  outroLayout = [];
  doTema = null;
  pedidos = [];
  aoGerar = () => {
    doTema = video({ situacao: 'montando', progresso: 0, passo: 'Conferindo a sincronia da webcam nas lives' });
    return json({ projeto_id: 'v1', ja_existia: false });
  };
  vi.stubGlobal('fetch', backend);
  vi.stubGlobal('addEventListener', vi.fn());
  vi.stubGlobal('removeEventListener', vi.fn());
});
afterEach(async () => {
  await tela?.limpar();
  vi.unstubAllGlobals();
});

describe('gerar o vídeo do roteiro', () => {
  it('sem passagem no roteiro, não oferece gerar', async () => {
    itens = [];
    await abrir();
    expect(botoes()).toEqual([]);
  });

  it('pede uma vez, mostra que está montando e chega sozinha ao vídeo pronto', { timeout: 15_000 }, async () => {
    await abrir();
    await clicar(tela.botao('Gerar vídeo'));
    expect(pedidos).toEqual(['gerar /api/montagens/t1/gerar']);
    expect(tela.texto()).toContain('Montando o vídeo… 0% · Conferindo a sincronia da webcam nas lives.');
    expect(botoes()).toEqual([]);
    expect(links()).toContainEqual(['Acompanhar', '/projetos/v1']);

    doTema = video({ situacao: 'montando', progresso: 42.4, passo: 'Montando o vídeo' });
    await esperar(3_100);
    expect(tela.texto()).toContain('Montando o vídeo… 42%. Pode seguir');

    doTema = video();
    await esperar(3_100);
    expect(links()).toContainEqual(['Abrir o vídeo', '/projetos/v1']);
  });

  it('grava antes a mudança que ainda não foi salva', async () => {
    await abrir();
    const [descer] = tela.achar((n) => n.nodeName === 'BUTTON' && /^Descer/.test(String(n.props['aria-label'])));
    await tela.disparar(descer, 'onClick');
    await clicar(tela.botao('Gerar vídeo'));
    expect(pedidos).toEqual(['gravar dois,um', 'gerar /api/montagens/t1/gerar']);
  });

  it('o que o backend recusa chega à tela, e dá para tentar de novo', async () => {
    aoGerar = () => json({ detail: 'Falta no disco o vídeo de: 00:01:00.' }, 400);
    await abrir();
    await clicar(tela.botao('Gerar vídeo'));
    expect(tela.texto()).toContain('Falta no disco o vídeo de: 00:01:00.');
    expect(botoes()).toEqual(['Gerar vídeo']);
  });

  it('com passagem sem vídeo, o botão não age e diz por quê', async () => {
    semVideo = ['um', 'que-nao-esta-no-roteiro'];
    await abrir();
    expect(tela.botao('Gerar vídeo').props.disabled).toBe(true);
    expect(tela.texto()).toContain('Falta o vídeo de uma passagem');
  });
});

describe('o que a tela diz antes de gerar', () => {
  it('quanto espaço a montagem pede, e se falta não deixa começar', async () => {
    await abrir();
    expect(tela.texto()).toContain('Pede 2,4 GB livres no disco enquanto monta.');
    await tela.limpar();
    disco.falta_espaco = true;
    await abrir();
    expect(tela.texto()).toContain('Falta espaço no disco: a montagem pede 2,4 GB livres.');
    expect(tela.botao('Gerar vídeo').props.disabled).toBe(true);
  });

  it('que passagens são de live com outro layout, pela posição na lista', async () => {
    await abrir();
    expect(tela.texto()).not.toContain('outro layout');
    await tela.limpar();
    outroLayout = ['dois'];
    await abrir();
    expect(tela.texto()).toContain('A passagem 2 é de uma live com outro layout.');
    await tela.limpar();
    outroLayout = ['um', 'dois'];
    await abrir();
    expect(tela.texto()).toContain('As passagens 1 e 2 são de lives com outro layout.');
    expect(tela.botao('Gerar vídeo').props.disabled).toBeFalsy();
  });
});

describe('o vídeo que já existe', () => {
  it('do roteiro atual, abre em vez de gerar', async () => {
    doTema = video();
    await abrir();
    expect(links()).toContainEqual(['Abrir o vídeo', '/projetos/v1']);
    expect(botoes()).toEqual([]);
  });

  it('do roteiro anterior, oferece gerar outro e abrir o que ficou', async () => {
    doTema = video({ do_roteiro_atual: false });
    await abrir();
    expect(tela.texto()).toContain('O roteiro mudou desde o último vídeo');
    expect(botoes()).toEqual(['Gerar outro vídeo']);
    expect(links()).toContainEqual(['Abrir o anterior', '/projetos/v1']);
  });

  it('que falhou diz o motivo e se gera de novo', async () => {
    doTema = video({ situacao: 'falhou', motivo: 'Acabou o disco.' });
    await abrir();
    expect(tela.texto()).toContain('A montagem falhou: Acabou o disco.');
    expect(botoes()).toEqual(['Gerar de novo']);
  });

  it('que o Limpar tirou do disco se gera de novo', async () => {
    doTema = video({ situacao: 'sem_arquivo' });
    await abrir();
    expect(tela.texto()).toContain('já saiu do disco');
    expect(botoes()).toEqual(['Gerar de novo']);
  });
});
