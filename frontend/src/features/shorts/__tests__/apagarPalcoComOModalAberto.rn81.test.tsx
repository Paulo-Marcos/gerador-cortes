import type { ReactElement } from 'react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { corteKey } from '@/shared/chavesDeCache';
import { usePalcoDoEscopo } from '@/features/channels/palcoDoEscopo';
import { PalcoDoShortNoModal, usePalcoDoShort } from '../PalcoDoShortNoModal';
import { useGuardarPresetDePalco } from '../palcoDoPreset';
import { PresetsDoPalco } from '../PresetsDoPalco';

// RN-81: apagar o preset que o corte segue tira dele o nome, o @ e o contorno. A tela tem de
// passar a mostrar o que o servidor usa, e o rascunho aberto, que nasceu do preset apagado, não
// pode voltar ao corte pela gravação automática. O servidor de mentira guarda o estado.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  globalThis.requestAnimationFrame = () => 0;
  const estado = {
    pedidos: [] as { metodo: string; url: string; corpo: Record<string, unknown> }[],
    contorno: { corte: null as number | null, preset: 7 as number | null },
    seguido: true,
    porEsteCorte: true,
    naPagina: undefined as number | undefined,
    /** O que o formulário do palco recebeu por último, e como mudá-lo. */
    rascunho: null as { contornoShort: number } | null,
    mudar: (_: object) => undefined as void,
  };
  const CANAL = 32;
  const json = (corpo: unknown, status = 200) => new Response(JSON.stringify(corpo), { status });
  globalThis.fetch = (async (pedido: Request) => {
    const { pathname, search } = new URL(pedido.url);
    const corpo = pedido.method === 'GET' ? {} : JSON.parse((await pedido.text()) || '{}');
    estado.pedidos.push({ metodo: pedido.method, url: pathname + search, corpo });
    if (pathname.endsWith('/quem-segue')) return json({ cortes: 1, cortes_com_ajustes: 0, lives: 0, canal: false });
    if (pathname.endsWith('/palco/do-escopo')) {
      if (pedido.method === 'PUT') estado.contorno.corte = corpo.componentes?.contorno_short ?? null;
      const herda = search.includes('com_heranca=true') ? estado.contorno.preset : null;
      const contorno_short = estado.contorno.corte ?? herda ?? CANAL;
      return json({ origem: estado.contorno.corte === null ? 'canal' : 'corte', efetivo: { ...PALCO, contorno_short } });
    }
    if (pedido.method === 'DELETE') {
      if (estado.seguido && search.includes('so_se_livre=true')) return json({ detail: 'em uso', codigo: 'palco_em_uso' }, 400);
      if (estado.seguido && estado.porEsteCorte) estado.contorno = { corte: null, preset: null };
      return new Response(null, { status: 204 });
    }
    return new Promise<Response>(() => {});
  }) as typeof fetch;
  const PALCO = {
    canal_id: 'k1', estilo: 'atual', contorno_short: CANAL, estilo_da_legenda: 'contorno', fundo: {}, fundo_short: {},
    cabecalho: { nome: 'Canal', handle: '@canal' }, placa: {}, cards: { ocultos: [] },
  };
  return estado;
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/features/channels/PalcoComponentesSection', () => ({
  rascunhoDe: (p: { contorno_short: number }) => ({ estilo: 'atual', contornoShort: p.contorno_short }),
  edicaoDe: (r: { contornoShort: number }) => ({ contorno_short: r.contornoShort }),
}));
vi.mock('@/features/channels/EdicaoDoPalco', () => ({ componentesDoRascunho: () => ({}) }));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({
  PalcoDoTipoNoModal: ({ rascunho, onMudar }: { rascunho: { contornoShort: number }; onMudar: (r: object) => void }) => {
    h.rascunho = rascunho;
    h.mudar = onMudar;
    return null;
  },
}));

const PRESET = { id: 'p1', nome: 'Rosto', tipo: 'palco_short', payload: {} };
const FOLGA_MS = 700;

/** O lápis dos padrões: outro modal, com a página atrás desenhando o palco do corte. */
function Lapis() {
  h.naPagina = usePalcoDoEscopo('short', 'live1', 'c1').data?.efetivo.contorno_short;
  const lapis = useGuardarPresetDePalco({ corteId: 'c1', editando: PRESET, jaEhPadrao: true, onClose: () => undefined });
  return <button onClick={lapis.apagar}>pelo lápis</button>;
}

function Modal() {
  const palco = usePalcoDoShort('c1', true);
  return (
    <>
      <PalcoDoShortNoModal palco={palco} />
      <PresetsDoPalco comoEstaHoje={() => ({}) as never} onAplicar={() => undefined} ocupado={false} palcoAberto={palco} />
    </>
  );
}

let tela: Tela;
const confirmar = vi.fn(() => true);
vi.stubGlobal('confirm', confirmar);
const passar = async (ms: number) => {
  await new Promise((r) => setTimeout(r, ms));
  await assentar();
};
const gravacoes = () => h.pedidos.filter((p) => p.metodo === 'PUT').map((p) => p.corpo.componentes);
const apagados = () => h.pedidos.filter((p) => p.metodo === 'DELETE').map((p) => p.url.split('/').at(-1));
const naLista = () => tela.achar((n) => n.props['aria-label'] === 'Apagar Rosto')[0];

async function abrir(corpo: ReactElement) {
  tela = await montarDialogo(corpo, clienteSemRede((c) => {
    c.setQueryData(corteKey('c1'), { id: 'c1', projeto_id: 'live1' });
    c.setQueryData(['canais'], { canais: [{ id: 'k1', ativo: true }] });
    c.setQueryData(['layout-presets', 'palco_short'], [PRESET]);
  }));
  await passar(20);
}

beforeEach(async () => {
  h.pedidos.length = 0;
  h.contorno = { corte: null, preset: 7 };
  h.seguido = true;
  h.porEsteCorte = true;
  confirmar.mockReset().mockReturnValue(true);
  await abrir(<Modal />);
});
afterEach(() => tela.limpar());

it('o contorno do preset herdado chega ao modal', () => {
  expect(h.rascunho?.contornoShort).toBe(7);
});

it('apagar pelo lápis atualiza a página atrás dele', async () => {
  await tela.limpar();
  await abrir(<Lapis />);
  expect(h.naPagina).toBe(7);
  await tela.disparar(tela.botao('pelo lápis'), 'onClick');
  await passar(20);
  expect(confirmar).toHaveBeenCalledOnce();
  expect(h.naPagina).toBe(32);
});

it('apagar pela lista mostra o que vale agora, e nada volta ao corte', async () => {
  await tela.disparar(naLista(), 'onClick');
  await passar(FOLGA_MS + 200);
  expect(confirmar).toHaveBeenCalledWith(expect.stringContaining('1 corte'));
  expect(h.contorno.preset).toBeNull();
  expect(h.rascunho?.contornoShort).toBe(32);
  expect(gravacoes()).toEqual([]);
});

it('o que se mudou logo antes de apagar o preset de outro corte não se perde', async () => {
  h.porEsteCorte = false;
  h.mudar({ estilo: 'atual', contornoShort: 9 });
  await assentar();
  await tela.disparar(naLista(), 'onClick');
  await passar(FOLGA_MS + 200);
  expect(gravacoes()).toEqual([{ contorno_short: 9 }]);
  expect(h.rascunho?.contornoShort).toBe(9);
});

it('na lista, a pergunta não depende de a contagem já ter chegado', async () => {
  confirmar.mockReturnValue(false);
  await tela.disparar(naLista(), 'onClick');
  await passar(20);
  expect(confirmar).toHaveBeenCalledOnce();
  expect(apagados()).toEqual(['p1?so_se_livre=true']);

  h.seguido = false;
  await tela.disparar(naLista(), 'onClick');
  await passar(20);
  expect(confirmar).toHaveBeenCalledOnce();
  expect(apagados()).toEqual(['p1?so_se_livre=true', 'p1?so_se_livre=true']);
});
