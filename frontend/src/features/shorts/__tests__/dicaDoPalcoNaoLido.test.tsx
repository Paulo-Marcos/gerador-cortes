import { afterEach, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { PresetDoPalcoModal } from '../PresetDoPalcoModal';
import type { ShortSugerido } from '../shortsApi';

// Quando a leitura do palco FALHA, esperar não resolve: a dica do "Salvar alterações" diz que o
// palco não foi lido, em vez de pedir para esperar.

vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const respostas: Record<string, unknown> = {
    '/api/cortes/c1': { id: 'c1', projeto_id: 'live1' },
    '/api/channels': { canais: [{ id: 'k1', ativo: true }] },
  };
  globalThis.fetch = (async (pedido: Request) => {
    const caminho = new URL(pedido.url).pathname;
    if (caminho.endsWith('/palco/do-escopo')) return new Response('{"detail":"banco ocupado"}', { status: 500 });
    if (caminho.endsWith('/palco/simular')) return new Response('{"regioes":{},"recortes":[]}');
    return respostas[caminho] ? new Response(JSON.stringify(respostas[caminho])) : new Promise<Response>(() => {});
  }) as typeof fetch;
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../DefinirPalcoModal', () => ({
  DefinirPalcoModal: ({ rascunho }: { rascunho: { rodape: React.ReactNode } }) => rascunho.rodape,
}));

let tela: Tela;
afterEach(() => tela.limpar());

it('com a leitura do palco falha, a dica de "Salvar alterações" diz que ele não foi lido', async () => {
  const base = { id: 's1', numero: 1, recortes_palco: {}, ajustes_palco: {}, palco_preset: '' } as unknown as ShortSugerido;
  tela = await montarDialogo(
    <PresetDoPalcoModal
      onClose={() => undefined} corteId="c1" presetId="p1" base={base} fonte={{ largura: 640, altura: 360 }}
      video={{ current: null }} tempoAtualSeg={0}
    />,
    clienteSemRede((qc) => {
      qc.setQueryData(['layout-presets', 'palco_short'], [{ id: 'p1', nome: 'Meu', tipo: 'palco_short', payload: {} }]);
      qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { palco_padrao: 'p1', disponiveis: [] });
    }),
  );
  await new Promise((r) => setTimeout(r, 20));
  await assentar();

  const salvar = tela.botao('Salvar alterações');
  expect(salvar.props.disabled).toBe(true);
  expect(salvar.props.title).toContain('não foi lido');
  expect(salvar.props.title).not.toContain('Espere');
});
