import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { ToastProvider } from '@/components/ui/toaster';
import type { PassagemComOrigem } from '@/features/editor/api/temas';
import { TemasPage } from '../../TemasPage';
import { MontagemPage } from '../MontagemPage';
import type { ItemDaMontagem } from '../montagensApi';

// RN-66, a tela inteira. De mentira só a rede e as duas peças do Radix que medem o DOM.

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

const passagem = (id: string, inicio: number, campos: Partial<PassagemComOrigem> = {}): PassagemComOrigem => ({
  id, tema: 'Platão', tema_id: 't1', inicio_seg: inicio, fim_seg: inicio + 30, fala: `fala ${id}`, anotacao: '',
  url_da_live: 'https://www.youtube.com/watch?v=abcdefghijk', data_da_live: '20261020', ...campos,
});
const item = (id: string, inicio: number, campos: Partial<ItemDaMontagem> = {}): ItemDaMontagem => ({
  passagem_id: id, inicio_seg: inicio, fim_seg: inicio + 30, fala: `fala ${id}`, titulo_da_live: '', pergunta: '', papel: null,
  url_da_live: 'https://www.youtube.com/watch?v=abcdefghijk', data_da_live: '20261020', ...campos,
});

let guardadas: PassagemComOrigem[];
let itens: ItemDaMontagem[];
let semVideo: string[];
let gravados: { passagem_id: string; pergunta: string; papel: string | null }[][];
let falhaAoGravar: boolean;
/** Segura ou derruba a leitura do roteiro. */
let antesDeLer: () => Promise<Response | void>;
let tela: ReturnType<typeof montarComElementos>;
let roteador: ReturnType<typeof createMemoryRouter>;

const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), { status, headers: { 'Content-Type': 'application/json' } });
const montagem = () => ({ tema_id: 't1', tema: 'Platão', itens, sem_video: semVideo });

async function backend(req: Request): Promise<Response> {
  const { pathname } = new URL(req.url);
  if (req.method === 'PUT') {
    if (falhaAoGravar) return json({ detail: 'O banco está ocupado.' }, 400);
    const corpo = (await req.json()) as { itens: (typeof gravados)[number] };
    gravados.push(corpo.itens);
    itens = corpo.itens.map((e) => ({ ...item(e.passagem_id, 0), ...itens.find((i) => i.passagem_id === e.passagem_id), ...e }) as ItemDaMontagem);
    return json(montagem());
  }
  if (pathname === '/api/montagens')
    return json({ montagens: itens.length ? [{ tema_id: 't1', tema: 'Platão', passagem_ids: itens.map((i) => i.passagem_id) }] : [] });
  if (pathname === '/api/montagens/t1') return (await antesDeLer()) ?? json(montagem());
  if (pathname.startsWith('/api/montagens/')) return json({ detail: 'Este tema já não existe.' }, 404);
  return json({ passagens: guardadas, espaco_dos_videos_mb: 0 });
}

const esperar = async (ms = 0) => {
  await assentar();
  if (ms) await new Promise((r) => setTimeout(r, ms));
  await assentar();
};
const passarOTempoDeGravar = () => esperar(650);

async function abrir(rota = '/temas/t1/montagem') {
  roteador = createMemoryRouter(
    [
      { path: '/temas', element: <TemasPage /> },
      { path: '/temas/:temaId/montagem', element: <MontagemPage /> },
    ],
    { initialEntries: [rota] },
  );
  tela = montarComElementos(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider><RouterProvider router={roteador} /></ToastProvider>
    </QueryClientProvider>,
  );
  await esperar();
}
const porRotulo = (rotulo: string) => {
  const [no] = tela.achar((n) => n.nodeName === 'BUTTON' && n.props['aria-label'] === rotulo);
  if (!no) throw new Error(`não achei "${rotulo}"; a tela diz: ${tela.texto()}`);
  return no;
};
const clicar = async (no: ReturnType<typeof porRotulo>) => {
  await tela.disparar(no, 'onClick');
  await esperar();
};
const noVideo = () => tela.achar((n) => n.nodeName === 'OL')[0]?.childNodes ?? [];
const ordem = () => noVideo().map((li) => /fala (\w+)/.exec(li.textContent)?.[1]);

beforeEach(() => {
  guardadas = [passagem('um', 60), passagem('dois', 120), passagem('outro', 0, { tema: 'Ética', tema_id: 't2' })];
  itens = [];
  semVideo = [];
  gravados = [];
  falhaAoGravar = false;
  antesDeLer = async () => undefined;
  vi.stubGlobal('fetch', backend);
  // O aviso ao fechar a janela: o DOM de teste não tem os eventos dela.
  vi.stubGlobal('addEventListener', vi.fn());
  vi.stubGlobal('removeEventListener', vi.fn());
});
afterEach(async () => {
  await tela?.limpar();
  vi.unstubAllGlobals();
});

describe('escolher', () => {
  it('oferece só as do tema, soma a duração e grava sozinha', async () => {
    await abrir();
    expect(tela.texto()).not.toContain('fala outro');
    await clicar(porRotulo('Adicionar ao vídeo 00:01:00 → 00:01:30'));
    await clicar(porRotulo('Adicionar ao vídeo 00:02:00 → 00:02:30'));
    expect(ordem()).toEqual(['um', 'dois']);
    expect(tela.texto()).toContain('2 passagens · 1:00');
    expect(tela.texto()).toContain('Todas já estão no vídeo');
    expect(tela.texto()).toContain('Salvando…');
    await passarOTempoDeGravar();
    expect(gravados.map((g) => g.map((e) => e.passagem_id))).toEqual([['um', 'dois']]);
    expect(tela.texto()).toContain('Tudo salvo');
  });

  it('reabre como estava, com a pergunta', async () => {
    itens = [item('dois', 120, { pergunta: 'E depois?' }), item('um', 60)];
    await abrir();
    expect(ordem()).toEqual(['dois', 'um']);
    expect(tela.achar((n) => n.nodeName === 'TEXTAREA').map((n) => n.props.value)).toEqual(['E depois?', '']);
  });

  it('não oferece gerar o vídeo, e diz por quê', async () => {
    itens = [item('um', 60)];
    await abrir();
    expect(tela.achar((n) => n.nodeName === 'BUTTON' && /gerar|renderizar/i.test(n.textContent))).toEqual([]);
    expect(tela.texto()).toContain('próxima etapa do app');
  });

  it('o tema que não existe dá o motivo', async () => {
    await abrir('/temas/t9/montagem');
    expect(tela.texto()).toContain('Este tema já não existe.');
  });
});

// Lista vazia apaga a montagem: a tela que não a leu não pode mandar nada.
describe('só grava depois de ler e de um gesto', () => {
  beforeEach(() => {
    itens = [item('um', 60, { pergunta: 'Por quê?' })];
  });
  const sair = async () => {
    await roteador.navigate('/temas');
    await passarOTempoDeGravar();
  };

  it('com a leitura lenta, espera sem oferecer nada, e sair não grava', async () => {
    let soltar = () => {};
    antesDeLer = () => new Promise<void>((ok) => { soltar = ok; });
    await abrir();
    await passarOTempoDeGravar();
    expect(tela.texto()).toContain('Buscando as passagens do tema…');
    expect(tela.achar((n) => n.nodeName === 'BUTTON')).toEqual([]);
    await sair();
    soltar();
    await passarOTempoDeGravar();
    expect(gravados).toEqual([]);
  });

  it('com a leitura que falhou, não grava, e tentar de novo traz o roteiro', async () => {
    antesDeLer = async () => json({ detail: 'O banco está ocupado.' }, 400);
    await abrir();
    await passarOTempoDeGravar();
    expect(tela.texto()).toContain('Não foi possível abrir a montagem');
    antesDeLer = async () => undefined;
    await clicar(tela.botao('Tentar de novo'));
    expect(ordem()).toEqual(['um']);
    await sair();
    expect(gravados).toEqual([]);
  });
});

describe('ordenar', () => {
  beforeEach(() => {
    itens = [item('um', 60, { pergunta: 'Primeira?' }), item('dois', 120), item('tres', 180)];
  });

  it('pelos botões, com a pergunta junto e o lugar anunciado', async () => {
    await abrir();
    expect(porRotulo('Subir 00:01:00 → 00:01:30').props.disabled).toBe(true);
    expect(porRotulo('Descer 00:03:00 → 00:03:30').props.disabled).toBe(true);
    await clicar(porRotulo('Descer 00:01:00 → 00:01:30'));
    expect(ordem()).toEqual(['dois', 'um', 'tres']);
    expect(tela.texto()).toContain('Passagem na posição 2 de 3');
    await passarOTempoDeGravar();
    expect(gravados[0].map((e) => [e.passagem_id, e.pergunta])).toEqual([['dois', ''], ['um', 'Primeira?'], ['tres', '']]);
  });

  it('arrastando pela alça; largar fora não muda nada', async () => {
    await abrir();
    const alca = () => tela.achar((n) => n.props.draggable === true)[0];
    const dataTransfer = { setData() {}, setDragImage() {} };
    await tela.disparar(alca(), 'onDragStart', { dataTransfer });
    await tela.disparar(noVideo()[2], 'onDragOver');
    await tela.disparar(alca(), 'onDragEnd');
    expect(ordem()).toEqual(['um', 'dois', 'tres']);
    await tela.disparar(alca(), 'onDragStart', { dataTransfer });
    await tela.disparar(noVideo()[2], 'onDrop');
    expect(ordem()).toEqual(['dois', 'tres', 'um']);
    await passarOTempoDeGravar();
    expect(gravados.map((g) => g.map((e) => e.passagem_id))).toEqual([['dois', 'tres', 'um']]);
  });
});

describe('a pergunta e o papel', () => {
  it('gravam o que foi escrito por último', async () => {
    itens = [item('um', 60)];
    await abrir();
    const campo = () => tela.achar((n) => n.nodeName === 'TEXTAREA')[0];
    await tela.digitar(campo(), 'Por');
    await tela.digitar(campo(), 'Por quê?');
    await clicar(tela.botao('Abertura'));
    await passarOTempoDeGravar();
    expect(gravados).toEqual([[{ passagem_id: 'um', pergunta: 'Por quê?', papel: 'abertura' }]]);
    await clicar(tela.botao('Sem papel definido'));
    await passarOTempoDeGravar();
    expect(gravados.at(-1)?.[0].papel).toBeNull();
  });
});

describe('tirar do vídeo', () => {
  it('sem nada a perder, sai direto e volta a ser oferecida', async () => {
    itens = [item('um', 60)];
    await abrir();
    await clicar(porRotulo('Tirar do vídeo 00:01:00 → 00:01:30'));
    expect(ordem()).toEqual([]);
    expect(porRotulo('Adicionar ao vídeo 00:01:00 → 00:01:30')).toBeTruthy();
    await passarOTempoDeGravar();
    expect(gravados).toEqual([[]]);
  });

  it.each([
    ['com pergunta escrita', [passagem('um', 60)], 'Por quê?', 'continua guardada em Temas'],
    ['guardada de novo com outro id', [passagem('um-de-novo', 60)], 'Por quê?', 'continua guardada em Temas'],
    ['a última cópia', [], '', 'esta é a última cópia'],
  ])('%s, pergunta antes', async (_, doTema, pergunta, aviso) => {
    guardadas = doTema;
    itens = [item('um', 60, { pergunta })];
    await abrir();
    await clicar(porRotulo('Tirar do vídeo 00:01:00 → 00:01:30'));
    expect(tela.texto()).toContain(aviso);
    expect(ordem()).toEqual(['um']);
    await clicar(tela.botao('Tirar do vídeo'));
    expect(ordem()).toEqual([]);
    await passarOTempoDeGravar();
    expect(gravados).toEqual([[]]);
  });
});

describe('passagem sem vídeo no disco', () => {
  it('fica na lista e diz isso, no vídeo e entre as que se pode escolher', async () => {
    itens = [item('um', 60)];
    semVideo = ['um', 'dois'];
    await abrir();
    expect(noVideo()[0].textContent).toContain('não está mais no disco');
    expect(tela.texto().split('não está mais no disco')).toHaveLength(3);
  });
});

describe('sair da tela', () => {
  it('espera gravar o que falta', async () => {
    await abrir();
    await clicar(porRotulo('Adicionar ao vídeo 00:01:00 → 00:01:30'));
    expect(addEventListener).toHaveBeenCalledWith('beforeunload', expect.any(Function));
    void roteador.navigate('/temas');
    await esperar();
    await esperar();
    expect(gravados).toHaveLength(1);
    expect(roteador.state.location.pathname).toBe('/temas');
    expect(tela.texto()).toContain('Vídeos em montagem');
  });

  it('se não grava, fica, diz por quê e só sai se o operador descartar', async () => {
    await abrir();
    falhaAoGravar = true;
    await clicar(porRotulo('Adicionar ao vídeo 00:01:00 → 00:01:30'));
    void roteador.navigate('/temas');
    await esperar();
    expect(roteador.state.location.pathname).toBe('/temas/t1/montagem');
    expect(tela.texto()).toContain('Não foi salvo: O banco está ocupado.');
    await clicar(tela.botao('Continuar editando'));
    expect(ordem()).toEqual(['um']);
    falhaAoGravar = false;
    await clicar(tela.botao('Tentar de novo'));
    expect(tela.texto()).toContain('Tudo salvo');
    falhaAoGravar = true;
    await clicar(porRotulo('Tirar do vídeo 00:01:00 → 00:01:30'));
    void roteador.navigate('/temas');
    await esperar();
    await clicar(tela.botao('Descartar'));
    expect(roteador.state.location.pathname).toBe('/temas');
  });
});

describe('na página dos temas', () => {
  const links = () => tela.achar((n) => n.nodeName === 'A').map((n) => [n.props.href, n.textContent.trim()]);

  it('com um tema escolhido, monta; já começado, continua', async () => {
    await abrir('/temas');
    expect(tela.texto()).toContain('Escolha um tema para montar um vídeo');
    await roteador.navigate('/temas?tema=t1');
    await esperar();
    expect(links()).toContainEqual(['/temas/t1/montagem', 'Montar vídeo']);
    await tela.limpar();
    itens = [item('um', 60)];
    await abrir('/temas?tema=t1');
    expect(links()).toContainEqual(['/temas/t1/montagem', 'Continuar o vídeo']);
  });

  it('o vídeo começado se acha mesmo sem passagem nenhuma guardada', async () => {
    guardadas = [];
    itens = [item('um', 60)];
    await abrir('/temas');
    expect(links()).toEqual([['/temas/t1/montagem', 'Platão · 1 passagem']]);
  });

  it('tirar do tema diz que o vídeo em montagem continua com ela', async () => {
    itens = [item('um', 60)];
    await abrir('/temas?tema=t1');
    await clicar(porRotulo('Tirar 00:01:00 → 00:01:30 de “Platão”'));
    expect(tela.texto()).toContain('continua com ela');
    await clicar(tela.botao('Cancelar'));
    await clicar(porRotulo('Tirar 00:02:00 → 00:02:30 de “Platão”'));
    expect(tela.texto()).toContain('A fala e a anotação guardadas são apagadas');
  });
});
