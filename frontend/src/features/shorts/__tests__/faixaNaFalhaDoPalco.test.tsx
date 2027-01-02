import { afterEach, expect, it, vi } from 'vitest';
import { assentar, No } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { corteKey } from '@/shared/chavesDeCache';
import { DefinirPalcoModal } from '../DefinirPalcoModal';
import { transcricaoDoCorteKey } from '../legendasDoCorte';
import type { ShortSugerido } from '../shortsApi';
import { shortsDoCorteKey } from '../useShortsDoCorte';

// A faixa do estilo no "Definir palco" do short: com a leitura do palco falhando, ela dizia "carregando…"
// ao lado do aviso de falha.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  globalThis.requestAnimationFrame = () => 0;
  const estado = { falha: false };
  globalThis.fetch = (async (pedido: Request) => {
    const doPalco = new URL(pedido.url).pathname.endsWith('/palco/do-escopo');
    if (doPalco && estado.falha) return new Response(JSON.stringify({ detail: 'banco ocupado' }), { status: 500 });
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
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({ PalcoDoTipoNoModal: () => null }));
Object.assign(No.prototype, { getContext: () => null });

const REGIOES = { pessoa: { x: 0, y: 0, w: 300, h: 400 } };
const TRECHO = {
  id: 's1', corte_id: 'c1', numero: 1, titulo: 'Trecho', inicio_seg: 0, fim_seg: 30, duracao_seg: 30, segmentos: [],
  arranjo_palco: 'cheia', ajustes_palco: {}, recortes_palco: REGIOES, palco_preset: '', palco_short_preset: '', moldura: 'palco',
} as unknown as ShortSugerido;
const PLANO = { arranjo: 'cheia', arranjos: [], recortes: [{}], ajustados: [], regioes: REGIOES, slots: {} } as never;

let tela: Tela;
const abrir = async () => {
  tela = await montarDialogo(
    <DefinirPalcoModal
      open onClose={() => undefined} short={TRECHO} corteId="c1" plano={PLANO} leitura={{ data: PLANO, isError: false } as never}
      fonte={{ largura: 1920, altura: 1080 }} video={{ current: null }} ocupado={false} tempoAtualSeg={0} onAplicar={() => undefined}
    />,
    clienteSemRede((qc) => {
      qc.setQueryData(corteKey('c1'), { id: 'c1', projeto_id: 'live1' });
      qc.setQueryData(['canais'], { canais: [{ id: 'k1', ativo: true }] });
      qc.setQueryData(['layout-presets', 'palco_short'], []);
      qc.setQueryData(shortsDoCorteKey('c1'), { shorts: [TRECHO] });
      qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { palco_padrao: '', herda: { id: '', nome: '', origem: '' }, disponiveis: [] });
      qc.setQueryData(transcricaoDoCorteKey('c1'), { fonte: '', palavras: [] });
    }),
  );
  await new Promise((r) => setTimeout(r, 20));
  await assentar();
};
const faixa = () => tela.achar((n) => n.props['aria-label'] === 'Estilo do palco')[0].textContent;

afterEach(() => tela.limpar());

it('com a leitura a caminho, a faixa diz que está carregando', async () => {
  h.falha = false;
  await abrir();
  expect(faixa()).toContain('carregando…');
});

it('com a leitura falhada, a faixa diz que o palco não foi lido', async () => {
  h.falha = true;
  await abrir();
  expect(tela.texto()).toContain('Não consegui ler o palco deste corte');
  expect(faixa()).toContain('palco não lido');
  expect(faixa()).not.toContain('carregando');
});
