import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { PalcoDoShortNoModal, usePalcoDoShort } from '../PalcoDoShortNoModal';
import { PresetDoPalcoModal } from '../PresetDoPalcoModal';
import { PresetsDoPalco } from '../PresetsDoPalco';
import type { ShortSugerido } from '../shortsApi';

// O palco do corte só é lido depois do corte (que diz a live) e dos canais (que dizem o ativo). Os
// presets esperam por ele (RN-81): se uma dessas leituras falha, a tela diz e deixa tentar de novo,
// senão os botões ficariam travados sem explicação.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  globalThis.requestAnimationFrame = () => 0;
  const PALCO = {
    canal_id: 'k1', estilo: 'atual', contorno_short: 9, fundo: 'grade', fundo_short: 'palco', estilo_da_legenda: 'contorno',
    cabecalho: { nome: 'Canal', handle: '@canal' }, placa: {}, cards: { ocultos: [] },
  };
  const respostas: Record<string, unknown> = {
    '/api/cortes/c1': { id: 'c1', projeto_id: 'live1' },
    '/api/channels': { canais: [{ id: 'k1', ativo: true }] },
    '/api/channels/k1/palco/do-escopo': { origem: 'canal', efetivo: PALCO },
  };
  const estado = { falham: [] as string[], preso: false, soltar: () => undefined as void };
  const json = (corpo: unknown, status = 200) => new Response(JSON.stringify(corpo), { status });
  globalThis.fetch = (async (pedido: Request) => {
    const caminho = new URL(pedido.url).pathname;
    if (estado.falham.includes(caminho)) return json({ detail: 'banco ocupado' }, 500);
    if (caminho.endsWith('/palco/simular')) return json({ regioes: {}, recortes: [] });
    if (!respostas[caminho]) return new Promise<Response>(() => {});
    if (estado.preso && caminho.endsWith('/do-escopo')) {
      return new Promise<Response>((r) => (estado.soltar = () => r(json(respostas[caminho]))));
    }
    return json(respostas[caminho]);
  }) as typeof fetch;
  return estado;
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({ PalcoDoTipoNoModal: () => null }));
vi.mock('../DefinirPalcoModal', () => ({
  DefinirPalcoModal: ({ rascunho }: { rascunho: { rodape: React.ReactNode } }) => rascunho.rodape,
}));

const AVISO = 'Não consegui ler o palco deste corte';
const PRESET = { id: 'p1', nome: 'Meu', tipo: 'palco_short', payload: {} };

function Modal() {
  const palco = usePalcoDoShort('c1', true);
  return (
    <>
      <PalcoDoShortNoModal palco={palco} />
      <PresetsDoPalco comoEstaHoje={() => ({}) as never} onAplicar={() => undefined} ocupado={palco.semLeitura} palcoAberto={palco} />
    </>
  );
}

let tela: Tela;
const montar = async (oQue: React.ReactElement) => {
  tela = await montarDialogo(oQue, clienteSemRede((qc) => {
    qc.setQueryData(['layout-presets', 'palco_short'], [PRESET]);
    qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { palco_padrao: 'p1', disponiveis: [] });
  }));
  await passar();
};
const passar = async () => {
  await new Promise((r) => setTimeout(r, 20));
  await assentar();
};
const travado = (rotulo: string) => Boolean(tela.botao(rotulo).props.disabled);

beforeEach(() => Object.assign(h, { falham: [], preso: false }));
afterEach(() => tela.limpar());

it.each([
  ['do corte', ['/api/cortes/c1']],
  ['dos canais', ['/api/channels']],
  ['das duas', ['/api/cortes/c1', '/api/channels']],
])('a falha na leitura %s avisa, e tentar de novo solta os presets', async (_, falham) => {
  h.falham = falham;
  await montar(<Modal />);
  expect(tela.texto()).toContain(AVISO);
  expect([travado('aplicar'), travado('regravar')]).toEqual([true, true]);

  h.falham = [];
  await tela.disparar(tela.botao('Tentar de novo'), 'onClick');
  await passar();
  expect(tela.texto()).not.toContain(AVISO);
  expect([travado('aplicar'), travado('regravar')]).toEqual([false, false]);
});

it('no editor do lápis, salvar espera o palco e a dica diz o que falta', async () => {
  h.preso = true;
  const base = { id: 's1', numero: 1, recortes_palco: {}, ajustes_palco: {}, palco_preset: '' } as unknown as ShortSugerido;
  await montar(
    <PresetDoPalcoModal
      onClose={() => undefined} corteId="c1" presetId="p1" base={base} fonte={{ largura: 640, altura: 360 }}
      video={{ current: null }} tempoAtualSeg={0}
    />,
  );
  expect(travado('Salvar alterações')).toBe(true);
  expect(tela.botao('Salvar alterações').props.title).toContain('palco do corte');

  h.soltar();
  await passar();
  expect(travado('Salvar alterações')).toBe(false);
  expect(tela.botao('Salvar alterações').props.title).toBeUndefined();
});
