import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { ToastProvider } from '@/components/ui/toaster';
import type { PassagemComOrigem } from '@/features/editor/api/temas';
import { LinkDosTemas } from '@/features/editor/temas/LinkDosTemas';
import { destinosDaPaleta, telaDaRota } from '@/upgrade/upgradeRoutes';
import { TemasPage } from '../TemasPage';

// RN-63, a página inteira: listar, filtrar, ordenar, voltar à live, anotar e desfazer.
// De mentira só a rede e as duas peças do Radix que medem o DOM.

vi.mock('@/lib/apiBase', async (original) => ({
  ...(await original<typeof import('@/lib/apiBase')>()),
  ORIGEM_API: 'http://backend.teste',
}));
vi.mock('@/components/ui/select', () => ({
  Select: ({ opcoes, onValueChange }: { opcoes: { valor: string; rotulo: string }[]; onValueChange: (v: string) => void }) => (
    <>{opcoes.map((o) => <button key={o.valor} type="button" onClick={() => onValueChange(o.valor)}>{o.rotulo}</button>)}</>
  ),
}));
vi.mock('@/components/ui/modal', () => ({
  Modal: ({ open, title, children }: { open: boolean; title: string; children: ReactNode }) =>
    open ? <div role="dialog">{title}{children}</div> : null,
}));

const passagem = (id: string, campos: Partial<PassagemComOrigem>): PassagemComOrigem => ({
  id, tema: 'Platão', tema_id: 't1', inicio_seg: 60, fim_seg: 90, fala: `fala ${id}`, anotacao: '',
  url_da_live: 'https://www.youtube.com/watch?v=abcdefghijk', data_da_live: '20261020', ...campos,
});

let guardadas: PassagemComOrigem[];
let pedidos: string[];
let falha: string | null;
let endereco: string;
let tela: ReturnType<typeof montarComElementos>;

const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), { status, headers: { 'Content-Type': 'application/json' } });

async function backend(req: Request): Promise<Response> {
  const { pathname } = new URL(req.url);
  if (req.method !== 'GET') pedidos.push(`${req.method} ${pathname}`);
  if (falha === req.method) return json({ detail: 'O banco está ocupado.' }, 400);
  const id = pathname.split('/')[4];
  if (req.method === 'PUT') {
    const { anotacao } = (await req.json()) as { anotacao: string };
    guardadas = guardadas.map((p) => (p.id === id ? { ...p, anotacao } : p));
    return new Response(null, { status: 204 });
  }
  if (req.method === 'DELETE') {
    guardadas = guardadas.filter((p) => p.id !== id);
    return new Response(null, { status: 204 });
  }
  return json({ passagens: guardadas });
}

function Endereco() {
  const { search } = useLocation();
  endereco = search;
  return null;
}

async function esperar() {
  await assentar();
  await assentar();
}
async function abrir(rota = '/temas') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  tela = montarComElementos(
    <QueryClientProvider client={qc}>
      <ToastProvider><MemoryRouter initialEntries={[rota]}><TemasPage /><Endereco /></MemoryRouter></ToastProvider>
    </QueryClientProvider>,
  );
  await esperar();
}
const clicar = async (nome: string) => {
  await tela.disparar(tela.botao(nome), 'onClick');
  await esperar();
};
const naTela = () => tela.achar((n) => n.nodeName === 'LI').length;
const posicoes = (...textos: string[]) => textos.map((t) => tela.texto().indexOf(t));

beforeEach(() => {
  guardadas = [
    passagem('um', { data_da_live: '20260101', anotacao: 'abre o vídeo' }),
    passagem('dois', { tema: 'Ética', tema_id: 't2', data_da_live: '20261220' }),
  ];
  pedidos = [];
  falha = null;
  vi.stubGlobal('fetch', backend);
});
afterEach(async () => {
  await tela?.limpar();
  vi.unstubAllGlobals();
});

describe('listar', () => {
  it('mostra o tema, a data, os tempos, a fala, a anotação e o link no ponto da live', async () => {
    await abrir();
    expect(naTela()).toBe(2);
    for (const t of ['Platão', 'Ética', 'Live de 01/01/2026', '00:01:00 → 00:01:30', '“fala um”', 'abre o vídeo'])
      expect(tela.texto()).toContain(t);
    const link = tela.achar((n) => n.nodeName === 'A')[0];
    expect(link.props).toMatchObject({ href: 'https://www.youtube.com/watch?v=abcdefghijk&t=60s', target: '_blank' });
  });

  it('sem nada guardado, diz por onde se começa', async () => {
    guardadas = [];
    await abrir();
    expect(tela.texto()).toContain('Nenhuma passagem guardada ainda');
    expect(tela.texto()).toContain('Guardar para um tema');
  });

  it('na falha, dá o motivo e tenta de novo', async () => {
    falha = 'GET';
    await abrir();
    expect(tela.texto()).toContain('Não foi possível carregar os temas');
    expect(tela.texto()).toContain('O banco está ocupado.');
    falha = null;
    await clicar('Tentar de novo');
    expect(naTela()).toBe(2);
  });

  it('a fala longa abre inteira a pedido', async () => {
    guardadas = [passagem('um', { fala: 'palavra '.repeat(80) })];
    await abrir();
    await clicar('Ver a fala inteira');
    expect(tela.texto()).toContain('Mostrar menos');
  });
});

describe('filtrar e ordenar', () => {
  it('pelo tema, que fica no endereço', async () => {
    await abrir();
    await tela.disparar(tela.achar((n) => n.nodeName === 'BUTTON' && n.props['aria-pressed'] === false)[0], 'onClick');
    await esperar();
    expect(endereco).toBe('?tema=t2');
    expect(tela.texto()).not.toContain('“fala um”');
  });

  it('pelo texto; sem resultado, oferece limpar a busca', async () => {
    await abrir('/temas?busca=nada-disso');
    expect(tela.texto()).toContain('Nenhuma passagem com esse texto');
    await clicar('Limpar busca');
    expect(endereco).toBe('');
    expect(naTela()).toBe(2);
    await tela.digitar(tela.achar((n) => n.props.name === 'busca')[0], 'abre');
    expect(naTela()).toBe(1);
  });

  it('pela data da live, que fica no endereço', async () => {
    await abrir();
    const [um, dois] = posicoes('“fala um”', '“fala dois”');
    expect(um).toBeLessThan(dois);
    await clicar('Lives mais recentes');
    expect(endereco).toBe('?ordem=live-recente');
    const [umAgora, doisAgora] = posicoes('“fala um”', '“fala dois”');
    expect(doisAgora).toBeLessThan(umAgora);
  });
});

describe('anotar', () => {
  const salvar = async () => {
    await tela.disparar(tela.achar((n) => n.nodeName === 'FORM')[0], 'onSubmit');
    await esperar();
  };
  const campo = () => tela.achar((n) => n.nodeName === 'TEXTAREA')[0];

  it('troca a anotação e volta à leitura', async () => {
    await abrir();
    await clicar('Editar anotação');
    await tela.digitar(campo(), 'fecha o vídeo');
    await salvar();
    expect(pedidos).toEqual(['PUT /api/temas/passagens/um/anotacao']);
    expect(tela.texto()).toContain('fecha o vídeo');
    expect(campo()).toBeUndefined();
  });

  it('na falha, o que foi escrito continua no campo', async () => {
    falha = 'PUT';
    await abrir();
    await clicar('Anotar o porquê');
    await tela.digitar(campo(), 'rascunho');
    await salvar();
    expect(campo().props.value).toBe('rascunho');
    expect(tela.texto()).toContain('O banco está ocupado.');
  });
});

describe('desfazer', () => {
  const tirarDePlatao = async () => {
    await tela.disparar(tela.achar((n) => String(n.props['aria-label']).startsWith('Tirar 00:01:00 → 00:01:30 de “Platão”'))[0], 'onClick');
    await esperar();
  };

  it('confirma antes, porque a fala guardada se perde', async () => {
    await abrir();
    await tirarDePlatao();
    expect(tela.texto()).toContain('Tirar de “Platão”?');
    await clicar('Cancelar');
    expect(pedidos).toEqual([]);
    await tirarDePlatao();
    await clicar('Tirar do tema');
    expect(pedidos).toEqual(['DELETE /api/temas/passagens/um']);
    expect(naTela()).toBe(1);
  });

  it('o tema que ficou vazio some, e o filtro volta a mostrar todos', async () => {
    await abrir('/temas?tema=t1');
    expect(naTela()).toBe(1);
    await tirarDePlatao();
    await clicar('Tirar do tema');
    expect(tela.texto()).not.toContain('Platão');
    expect(tela.texto()).toContain('“fala dois”');
  });
});

describe('como se chega', () => {
  it('a rota é a tela Temas, e o Ctrl K a oferece', () => {
    expect(telaDaRota('/temas')).toBe('temas');
    expect(destinosDaPaleta()).toContainEqual(expect.objectContaining({ texto: 'Temas', ir: '/temas' }));
  });
  it('o painel do corte leva a ela', () => {
    expect(renderToStaticMarkup(<MemoryRouter><LinkDosTemas /></MemoryRouter>)).toMatch(/href="\/temas".*Ver todos os temas/);
  });
});
