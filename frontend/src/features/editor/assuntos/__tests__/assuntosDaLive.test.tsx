import { createContext, useContext, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { No, assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { ToastProvider } from '@/components/ui/toaster';
import type { MapaDeAssuntos } from '../../api/assuntos';
import { AssuntosDaLive } from '../AssuntosDaLive';

// RN-75, na tela: o assunto do momento acompanha o player, a lista leva ao ponto da live, e
// a falha tem motivo e "Tentar de novo". Só o Radix, que mede o DOM, e a rede são de mentira.

const foco = vi.hoisted(() => ({ ativo: false }));
vi.mock('@/upgrade/useModoFoco', () => ({ useModoFocoAtivo: () => foco.ativo }));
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

const PRONTO: MapaDeAssuntos = {
  situacao: 'pronto',
  motivo: '',
  assuntos: [
    { id: 'a', titulo: 'Sem fala', inicio_seg: 0, fim_seg: 200, resumo: '', tema_sugerido: '', sem_fala: true },
    { id: 'b', titulo: 'Conta de luz', inicio_seg: 200, fim_seg: 920, resumo: 'O que muda.', tema_sugerido: 'Energia', sem_fala: false },
    { id: 'c', titulo: 'Escola', inicio_seg: 920, fim_seg: 4820, resumo: '', tema_sugerido: '', sem_fala: false },
  ],
};
const vazio = (situacao: MapaDeAssuntos['situacao'], motivo = ''): MapaDeAssuntos => ({ situacao, motivo, assuntos: [] });

let mapa: MapaDeAssuntos;
let status: number;
let pedidos: string[];
let tela: ReturnType<typeof montarComElementos>;
const irPara = vi.fn();
/** O nó de mentira não rola: guarda quem a lista pôs à vista ao abrir. */
const postosAVista: No[] = [];

const json = (corpo: unknown, codigo = 200) =>
  new Response(JSON.stringify(corpo), { status: codigo, headers: { 'Content-Type': 'application/json' } });

async function backend(req: Request): Promise<Response> {
  if (req.method === 'POST') {
    pedidos.push(new URL(req.url).pathname);
    mapa = vazio('gerando');
    return json({ message: 'Separando os assuntos da live.' }, 202);
  }
  return status === 200 ? json(mapa) : json({ detail: 'Banco ocupado.' }, status);
}

async function esperar() {
  await assentar();
  await assentar();
}

async function abrir(currentTime = 300) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  tela = montarComElementos(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <AssuntosDaLive projetoId="live" currentTime={currentTime} onIrPara={irPara} />
      </ToastProvider>
    </QueryClientProvider>,
  );
  await esperar();
}

const doMomento = () => tela.achar((n) => n.props['data-parte'] === 'assunto-do-momento')[0];
const abrirALista = async () => {
  await tela.disparar(tela.achar((n) => n.nodeName === 'BUTTON' && 'data-gatilho' in n.props)[0], 'onClick');
  await esperar();
};
const atual = () => tela.achar((n) => n.nodeName === 'BUTTON' && n.props['aria-current'] === true);

beforeEach(() => {
  mapa = PRONTO;
  status = 200;
  pedidos = [];
  foco.ativo = false;
  irPara.mockReset();
  postosAVista.length = 0;
  Object.assign(No.prototype, { scrollIntoView(this: No) { postosAVista.push(this); } });
  vi.stubGlobal('fetch', backend);
});
afterEach(async () => {
  await tela.limpar();
  vi.unstubAllGlobals();
});

describe('com o mapa pronto', () => {
  it('destaca o assunto do ponto em que o player está', async () => {
    await abrir(1000);
    expect(doMomento().props.title).toBe('Escola');
    expect(tela.texto()).toContain('0:15:20 – 1:20:20');
    expect(tela.texto()).toContain('Assuntos · 2');
  });

  it('a lista mostra intervalo, duração, resumo e tema, e marca o do momento', async () => {
    await abrir();
    await abrirALista();
    const texto = tela.texto();
    for (const parte of ['0:03:20 – 0:15:20', '12 min', '1 h 05', 'O que muda.', 'Tema sugerido: Energia', 'Sem fala']) {
      expect(texto).toContain(parte);
    }
    expect(atual()).toHaveLength(1);
    expect(postosAVista).toHaveLength(1);
    expect(postosAVista[0].childNodes).toContain(atual()[0]);
  });

  it('clicar num assunto leva o player ao começo dele, e a lista segue aberta', async () => {
    await abrir();
    await abrirALista();
    const itens = tela.achar((n) => n.nodeName === 'BUTTON' && String(n.props.className).includes('flex-col'));
    await tela.disparar(itens[2], 'onClick');
    expect(irPara).toHaveBeenCalledWith(920);
    expect(tela.texto()).toContain('Assuntos da live');
  });

  it('é só leitura: nada na lista muda o mapa', async () => {
    await abrir();
    await abrirALista();
    expect(pedidos).toEqual([]);
    expect(tela.texto()).not.toContain('Gerar assuntos');
  });
});

describe('sem o mapa', () => {
  it('a live antiga oferece gerar, e o clique vira "Separando"', async () => {
    mapa = vazio('sem_mapa');
    await abrir();
    await tela.disparar(tela.botao('Gerar assuntos'), 'onClick');
    await esperar();
    expect(pedidos).toEqual(['/api/projetos/live/assuntos']);
    expect(tela.texto()).toContain('Separando os assuntos da live…');
  });

  it('a falha diz o motivo e deixa tentar de novo', async () => {
    mapa = vazio('falhou', 'Claude: Sessão vencida');
    await abrir();
    expect(tela.texto()).toContain('Claude: Sessão vencida');
    await tela.disparar(tela.botao('Tentar de novo'), 'onClick');
    await esperar();
    expect(pedidos).toHaveLength(1);
  });

  it('com a análise no meio, avisa quando sai, sem botão', async () => {
    mapa = vazio('na_fila');
    await abrir();
    expect(tela.texto()).toContain('saem no fim da análise');
    expect(tela.achar((n) => n.nodeName === 'BUTTON')).toHaveLength(0);
  });

  it('sem transcrição ou no vídeo montado, não aparece nada', async () => {
    mapa = vazio('indisponivel');
    await abrir();
    expect(tela.achar((n) => n.props['data-parte'] === 'assuntos-da-live')).toHaveLength(0);
  });

  it('o backend que não responde não some calado', async () => {
    status = 500;
    await abrir();
    expect(tela.texto()).toContain('Não foi possível ler os assuntos');
    status = 200;
    await tela.disparar(tela.botao('Tentar de novo'), 'onClick');
    await esperar();
    expect(doMomento().props.title).toBe('Conta de luz');
  });
});

it('no modo foco a linha sai', async () => {
  foco.ativo = true;
  await abrir();
  expect(tela.achar((n) => n.props['data-parte'] === 'assuntos-da-live')).toHaveLength(0);
});
