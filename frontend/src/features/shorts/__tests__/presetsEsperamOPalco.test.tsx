import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { assentar, No } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { corteKey } from '@/shared/chavesDeCache';
import { DefinirPalcoModal } from '../DefinirPalcoModal';
import { transcricaoDoCorteKey } from '../legendasDoCorte';
import type { ShortSugerido } from '../shortsApi';
import { shortsDoCorteKey } from '../useShortsDoCorte';

// Aberto o "Definir palco", o palco do corte (nome, @, contorno) vem do servidor. Regravar um preset
// antes de ele chegar gravava o preset sem essa parte, e aplicar um perdia a do preset (RN-81).

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  globalThis.requestAnimationFrame = () => 0;
  const PALCO = {
    canal_id: 'k1', estilo: 'atual', contorno_short: 9, fundo: 'grade', fundo_short: 'palco', estilo_da_legenda: 'contorno',
    cabecalho: { nome: 'Canal', handle: '@canal' }, placa: {}, cards: { ocultos: [] },
  };
  const estado = { chegar: () => undefined as void, gravados: [] as { palco?: { contorno_short: number } }[] };
  const json = (corpo: unknown) => new Response(JSON.stringify(corpo));
  globalThis.fetch = (async (pedido: Request) => {
    const caminho = new URL(pedido.url).pathname;
    if (pedido.method === 'PUT' && caminho.includes('/presets/layout/')) {
      const { payload } = JSON.parse(await pedido.text());
      estado.gravados.push(payload);
      return json({ id: 'p1', nome: 'Meu', tipo: 'palco_short', payload });
    }
    if (caminho.endsWith('/palco/do-escopo')) {
      return new Promise<Response>((r) => (estado.chegar = () => r(json({ origem: 'canal', efetivo: PALCO }))));
    }
    return new Promise<Response>(() => {});
  }) as typeof fetch;
  return estado;
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../PalcoPrevia', () => ({ PalcoPrevia: () => null }));
vi.mock('../EditorDePalco', () => ({ EditorDePalco: () => null, CamposDoPalco: () => null }));
vi.mock('../EditorDeRecorte', () => ({ EditorDeRecorte: () => null }));
vi.mock('../PalcoDoCorte', () => ({ PalcoDoCorte: () => null }));
vi.mock('../LegendaArrastavel', () => ({ LegendaArrastavel: () => null }));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: () => null, FundosDoLimpo: () => null }));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({ PalcoDoTipoNoModal: () => null }));
Object.assign(No.prototype, { getContext: () => null });

const REGIOES = { pessoa: { x: 0, y: 0, w: 300, h: 400 } };
const TRECHO = {
  id: 's1', corte_id: 'c1', numero: 1, titulo: 'Trecho', inicio_seg: 0, fim_seg: 30, duracao_seg: 30, segmentos: [],
  arranjo_palco: 'cheia', ajustes_palco: {}, recortes_palco: REGIOES, palco_preset: '', palco_short_preset: '', moldura: 'palco',
} as unknown as ShortSugerido;
const PLANO = { arranjo: 'cheia', arranjos: [], recortes: [{}], ajustados: [], regioes: REGIOES, slots: {} } as never;
const PRESET = { id: 'p1', nome: 'Meu', tipo: 'palco_short', payload: { recortes: REGIOES, palco: { contorno_short: 9 } } };

let tela: Tela;
vi.stubGlobal('confirm', () => true);
const botao = (rotulo: string) => tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent.trim() === rotulo)[0];
const travados = () => ['aplicar', 'regravar'].map((rotulo) => Boolean(botao(rotulo).props.disabled));

beforeEach(async () => {
  h.gravados = [];
  tela = await montarDialogo(
    <DefinirPalcoModal
      open onClose={() => undefined} short={TRECHO} corteId="c1" plano={PLANO} leitura={{ data: PLANO, isError: false } as never}
      fonte={{ largura: 1920, altura: 1080 }} video={{ current: null }} ocupado={false} tempoAtualSeg={0} onAplicar={() => undefined}
    />,
    clienteSemRede((qc) => {
      qc.setQueryData(corteKey('c1'), { id: 'c1', projeto_id: 'live1' });
      qc.setQueryData(['canais'], { canais: [{ id: 'k1', ativo: true }] });
      qc.setQueryData(['layout-presets', 'palco_short'], [PRESET]);
      qc.setQueryData(shortsDoCorteKey('c1'), { shorts: [TRECHO] });
      qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { palco_padrao: '', herda: { id: '', nome: '', origem: '' }, disponiveis: [] });
      qc.setQueryData(transcricaoDoCorteKey('c1'), { fonte: '', palavras: [] });
    }),
  );
  await assentar();
});
afterEach(() => tela.limpar());

it('ao abrir, aplicar e regravar esperam o palco do corte, e o preset regravado o leva', async () => {
  expect(travados()).toEqual([true, true]);
  expect(botao('regravar').props.title).toContain('Falta ler');

  h.chegar();
  await assentar();
  expect(travados()).toEqual([false, false]);
  await tela.disparar(botao('regravar'), 'onClick');
  await assentar();
  expect(h.gravados.map((payload) => payload.palco?.contorno_short)).toEqual([9]);
});
