import { createContext, useContext, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { ToastProvider } from '@/components/ui/toaster';
import type { Corte } from '@/types/models';
import type { GuardarPassagemRequest, PassagemGuardada } from '../../api/temas';
import { GuardarParaTema } from '../GuardarParaTema';

// RN-60, o gesto inteiro na tela: abrir o painel, escolher o corte ou um intervalo, o tema
// e a anotação, guardar, ver o que já foi guardado e desfazer. O painel é o de verdade; só
// o posicionamento do Radix (que mede o DOM) e a rede são de mentira.

vi.mock('@radix-ui/react-popover', () => {
  const Estado = createContext({ aberto: false, mudar: (_: boolean) => {} });
  type Filhos = { children?: ReactNode };
  return {
    Root: ({ open, onOpenChange, children }: Filhos & { open: boolean; onOpenChange: (o: boolean) => void }) => (
      <Estado.Provider value={{ aberto: open, mudar: onOpenChange }}>{children}</Estado.Provider>
    ),
    Trigger: function Trigger({ children }: Filhos) {
      const { aberto, mudar } = useContext(Estado);
      return <button type="button" data-gatilho="" onClick={() => mudar(!aberto)}>{children}</button>;
    },
    Portal: ({ children }: Filhos) => <>{children}</>,
    Content: function Content({ children }: Filhos) {
      return useContext(Estado).aberto ? <div role="dialog">{children}</div> : null;
    },
    Close: ({ children }: Filhos) => <>{children}</>,
    Anchor: () => null,
  };
});
vi.mock('@/lib/apiBase', async (original) => ({
  ...(await original<typeof import('@/lib/apiBase')>()),
  ORIGEM_API: 'http://backend.teste',
}));
vi.mock('@/lib/containerDoPortal', () => ({ containerDoPortal: () => undefined }));
vi.mock('@radix-ui/react-toggle-group', () => {
  const Escolha = createContext((_: string) => {});
  type Filhos = { children?: ReactNode };
  return {
    Root: ({ children, onValueChange }: Filhos & { onValueChange: (v: string) => void }) => (
      <Escolha.Provider value={onValueChange}>{children}</Escolha.Provider>
    ),
    Item: function Item({ value, children }: Filhos & { value: string }) {
      const escolher = useContext(Escolha);
      return <button type="button" onClick={() => escolher(value)}>{children}</button>;
    },
  };
});

const CORTE = { id: 'c1', inicio_seg: 600, fim_seg: 720, desvios: [] } as unknown as Corte;
const PASSAGEM: PassagemGuardada = {
  id: 'p1', tema: 'Platão', inicio_seg: 600, fim_seg: 720, fala: 'a caverna', anotacao: 'abre o vídeo',
};

let guardadas: PassagemGuardada[];
let pedidos: { metodo: string; caminho: string; corpo?: GuardarPassagemRequest }[];
let falha: { rota: string; status: number } | null;
let tela: ReturnType<typeof montarComElementos>;

const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), { status, headers: { 'Content-Type': 'application/json' } });

async function backend(req: Request): Promise<Response> {
  const caminho = new URL(req.url).pathname;
  const corpo = req.method === 'POST' ? ((await req.json()) as GuardarPassagemRequest) : undefined;
  if (req.method !== 'GET') pedidos.push({ metodo: req.method, caminho, corpo });
  if (falha && `${req.method} ${caminho}` === falha.rota) return json({ detail: 'Não deu.' }, falha.status);
  if (corpo) {
    const passagem = { id: `p${guardadas.length + 1}`, fala: 'fala', ...corpo, anotacao: corpo.anotacao ?? '' };
    guardadas = [...guardadas, passagem];
    return json({ passagem, ja_guardada: false });
  }
  if (req.method === 'DELETE') {
    guardadas = guardadas.filter((p) => !caminho.endsWith(`/${p.id}`));
    return new Response(null, { status: 204 });
  }
  if (caminho === '/api/temas') {
    return json({ temas: [...new Set(guardadas.map((p) => p.tema))].map((nome) => ({ id: nome, nome })) });
  }
  return json({ passagens: guardadas });
}

async function esperar() {
  await assentar();
  await assentar();
}

async function abrir(corte = CORTE, currentTime = 0) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  tela = montarComElementos(
    <QueryClientProvider client={qc}>
      <ToastProvider><GuardarParaTema corte={corte} currentTime={currentTime} /></ToastProvider>
    </QueryClientProvider>,
  );
  await esperar();
  await alternarPainel();
}

const alternarPainel = async () => {
  await tela.disparar(tela.achar((n) => n.nodeName === 'BUTTON' && 'data-gatilho' in n.props)[0], 'onClick');
  await esperar();
};
const campo = (nome: string) => tela.achar((n) => n.props.name === nome)[0];
const enviar = async () => {
  await tela.disparar(tela.achar((n) => n.nodeName === 'FORM')[0], 'onSubmit');
  await esperar();
};

beforeEach(() => {
  guardadas = [];
  pedidos = [];
  falha = null;
  vi.stubGlobal('fetch', backend);
});
afterEach(async () => {
  await tela.limpar();
  vi.unstubAllGlobals();
});

describe('guardar', () => {
  it('o corte inteiro, num tema novo, com a anotação', async () => {
    await abrir();
    expect(tela.texto()).toContain('Nada guardado deste corte ainda.');

    await tela.digitar(campo('tema'), 'Platão');
    await tela.digitar(campo('anotacao'), 'abre o vídeo');
    expect(tela.texto()).toContain('Criar “Platão” e guardar');
    await enviar();

    expect(pedidos).toEqual([
      {
        metodo: 'POST',
        caminho: '/api/temas/passagens-do-corte/c1',
        corpo: { tema: 'Platão', inicio_seg: 600, fim_seg: 720, anotacao: 'abre o vídeo' },
      },
    ]);
    expect(tela.texto()).toContain('Guardar para um tema · 1');
    expect(tela.texto()).toContain('Guardado em “Platão”.');
    expect(campo('anotacao').props.value).toBe('');

    // A confirmação é da passagem que acabou de sair: some ao escrever a próxima.
    await tela.digitar(campo('anotacao'), 'outra');
    expect(tela.texto()).not.toContain('Guardado em “Platão”.');
  });

  it('um intervalo, marcado pelo tempo do player, num tema que já existe', async () => {
    guardadas = [PASSAGEM];
    await abrir(CORTE, 630.25);
    await tela.disparar(tela.botao('Um intervalo'), 'onClick');
    const usarAgora = tela.achar((n) => n.props['aria-label'] === 'Usar tempo atual no início')[0];
    await tela.disparar(usarAgora, 'onClick');
    await tela.digitar(campo('fim_hms'), '00:11:00');
    await tela.disparar(tela.botao('Platão'), 'onClick');
    expect(tela.texto()).toContain('Guardar em “Platão”');
    await enviar();

    expect(pedidos[0].corpo).toEqual({ tema: 'Platão', inicio_seg: 630.25, fim_seg: 660, anotacao: '' });
  });

  it('sem tema ou com o intervalo ao contrário, nada sai', async () => {
    await abrir();
    await enviar();
    await tela.digitar(campo('tema'), 'Platão');
    await tela.disparar(tela.botao('Um intervalo'), 'onClick');
    await tela.digitar(campo('fim_hms'), '00:01:00');
    expect(tela.texto()).toContain('O fim precisa vir depois do início.');
    await enviar();

    expect(pedidos).toEqual([]);
  });

  it('se o backend recusa, a tela diz e mantém o que foi escrito', async () => {
    falha = { rota: 'POST /api/temas/passagens-do-corte/c1', status: 400 };
    await abrir();
    await tela.digitar(campo('tema'), 'Platão');
    await tela.digitar(campo('anotacao'), 'abre o vídeo');
    await enviar();

    expect(tela.texto()).toContain('Não deu.');
    expect(campo('anotacao').props.value).toBe('abre o vídeo');
  });

  it('fechar o painel não perde o que foi escrito', async () => {
    await abrir();
    await tela.digitar(campo('anotacao'), 'abre o vídeo');
    await alternarPainel();
    expect(campo('anotacao')).toBeUndefined();
    await alternarPainel();

    expect(campo('anotacao').props.value).toBe('abre o vídeo');
  });

  it('com trechos tirados do corte, avisa que eles vão junto', async () => {
    await abrir({ ...CORTE, desvios: [{ inicio_seg: 610, fim_seg: 620 }] } as unknown as Corte);
    expect(tela.texto()).toContain('com os trechos que você tirou do corte');
  });
});

describe('o que já foi guardado', () => {
  it('mostra o tema, os tempos, a anotação e a fala', async () => {
    guardadas = [PASSAGEM, { ...PASSAGEM, id: 'p2', tema: 'Ética', fala: '' }];
    await abrir();
    for (const parte of ['Platão', '00:10:00 → 00:12:00', 'abre o vídeo', 'a caverna', 'Sem fala transcrita']) {
      expect(tela.texto()).toContain(parte);
    }
  });

  it('desfaz a passagem certa', async () => {
    guardadas = [PASSAGEM, { ...PASSAGEM, id: 'p2', tema: 'Ética' }];
    await abrir();
    const tirar = tela.achar((n) => n.props['aria-label'] === 'Tirar 00:10:00 → 00:12:00 de “Ética”')[0];
    await tela.disparar(tirar, 'onClick');
    await esperar();

    expect(pedidos.map((p) => [p.metodo, p.caminho])).toEqual([['DELETE', '/api/temas/passagens/p2']]);
    expect(guardadas).toEqual([PASSAGEM]);
    expect(tela.texto()).toContain('Guardar para um tema · 1');
  });

  it('se a leitura falha, diz o que houve em vez de "nada guardado"', async () => {
    falha = { rota: 'GET /api/temas/passagens-do-corte/c1', status: 500 };
    await abrir();
    expect(tela.texto()).toContain('Não foi possível ver o que já foi guardado');
    expect(tela.texto()).not.toContain('Nada guardado deste corte ainda.');
  });
});
