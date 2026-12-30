import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { corteKey } from '@/shared/chavesDeCache';
import { PalcoDoShortNoModal, usePalcoDoShort } from '../PalcoDoShortNoModal';
import { PresetsDoPalco } from '../PresetsDoPalco';

// Apagado o preset que o corte segue, o palco que a tela conhece não existe mais. Enquanto o novo
// não chega, ou se ele não chegar, não há o que editar: mexer no contorno gravaria no corte o
// nome e o @ do preset apagado, e a releitura seguinte os gravaria sozinha (RN-81).

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  globalThis.requestAnimationFrame = () => 0;
  const estado = {
    contorno: 7,
    apagado: false,
    /** Como o servidor responde à leitura do palco depois de apagar. */
    leitura: 'responde' as 'responde' | 'falha' | 'demora',
    soltar: () => undefined as void,
    gravacoes: [] as unknown[],
  };
  const json = (corpo: unknown, status = 200) => new Response(JSON.stringify(corpo), { status });
  const palco = () => json({ origem: 'canal', efetivo: { canal_id: 'k1', estilo: 'atual', contorno_short: estado.contorno } });
  globalThis.fetch = (async (pedido: Request) => {
    const { pathname, search } = new URL(pedido.url);
    if (pathname.endsWith('/quem-segue')) return json({ cortes: 1, cortes_com_ajustes: 0, lives: 0, canal: false });
    if (pedido.method === 'PUT') estado.gravacoes.push(await pedido.text());
    if (pathname.endsWith('/palco/do-escopo')) {
      if (estado.apagado && estado.leitura === 'falha') return json({ detail: 'banco ocupado' }, 500);
      if (estado.apagado && estado.leitura === 'demora') return new Promise((r) => (estado.soltar = () => r(palco())));
      return palco();
    }
    if (pedido.method === 'DELETE') {
      if (search.includes('so_se_livre=true')) return json({ detail: 'em uso', codigo: 'palco_em_uso' }, 400);
      Object.assign(estado, { contorno: 32, apagado: true });
      return new Response(null, { status: 204 });
    }
    return new Promise<Response>(() => {});
  }) as typeof fetch;
  return estado;
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/features/channels/PalcoComponentesSection', () => ({
  rascunhoDe: (p: { contorno_short: number }) => ({ estilo: 'atual', contornoShort: p.contorno_short }),
  edicaoDe: (r: { contornoShort: number }) => ({ contorno_short: r.contornoShort }),
}));
vi.mock('@/features/channels/EdicaoDoPalco', () => ({ componentesDoRascunho: () => ({}) }));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({
  PalcoDoTipoNoModal: ({ rascunho }: { rascunho: { contornoShort: number } }) => <i data-contorno={rascunho.contornoShort} />,
}));

const PRESET = { id: 'p1', nome: 'Rosto', tipo: 'palco_short', payload: {} };
const FOLGA_MS = 700;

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
vi.stubGlobal('confirm', () => true);
const passar = async (ms: number) => {
  await new Promise((r) => setTimeout(r, ms));
  await assentar();
};
const noFormulario = () => tela.achar((n) => n.props['data-contorno'] !== undefined).map((n) => n.props['data-contorno']);
const apagar = async () => {
  await tela.disparar(tela.achar((n) => n.props['aria-label'] === 'Apagar Rosto')[0], 'onClick');
  await passar(20);
};

beforeEach(async () => {
  Object.assign(h, { contorno: 7, apagado: false, leitura: 'responde', gravacoes: [] });
  tela = await montarDialogo(<Modal />, clienteSemRede((c) => {
    c.setQueryData(corteKey('c1'), { id: 'c1', projeto_id: 'live1' });
    c.setQueryData(['canais'], { canais: [{ id: 'k1', ativo: true }] });
    c.setQueryData(['layout-presets', 'palco_short'], [PRESET]);
  }));
  await passar(20);
  expect(noFormulario()).toEqual([7]);
});
afterEach(() => tela.limpar());

it('se a releitura falha, diz que falhou e não deixa editar o palco apagado', async () => {
  h.leitura = 'falha';
  await apagar();
  expect(noFormulario()).toEqual([]);
  expect(tela.texto()).toContain('Não consegui ler o palco deste corte');

  h.leitura = 'responde';
  await tela.disparar(tela.botao('Tentar de novo'), 'onClick');
  await passar(FOLGA_MS + 200);
  expect(noFormulario()).toEqual([32]);
  expect(tela.texto()).not.toContain('Não consegui ler o palco deste corte');
  expect(h.gravacoes).toEqual([]);
});

it('enquanto a releitura não chega, o palco apagado já saiu da tela', async () => {
  h.leitura = 'demora';
  await apagar();
  expect(noFormulario()).toEqual([]);
  h.soltar();
  await passar(FOLGA_MS + 200);
  expect(noFormulario()).toEqual([32]);
  expect(h.gravacoes).toEqual([]);
});
