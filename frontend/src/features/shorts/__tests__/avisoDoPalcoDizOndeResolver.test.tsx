import { afterEach, describe, expect, it, vi } from 'vitest';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { lerAvisosDoShort } from '../AvisoDoTrecho';
import { PublicarEmLoteModal } from '../PublicarEmLoteModal';
import type { ShortDoLote } from '../selecaoDoLote';

// D-1347: a central, a prateleira e o lote não têm o botão de renderizar de novo. O aviso
// diz onde ele fica, com o nome que o app dá à tela ("Voltar à edição").

vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  globalThis.fetch = (() => new Promise<Response>(() => {})) as typeof fetch;
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));

const O_QUE_FAZER = 'Renderize de novo antes de publicar. O botão fica no menu do cartão, na edição dos shorts.';

let tela: Tela | undefined;
afterEach(async () => {
  await tela?.limpar();
});

describe('o aviso do palco diz onde resolver', () => {
  it('no texto do aviso do vídeo', () => {
    const [aviso] = lerAvisosDoShort({ saiu_sem_palco: 'video' });
    expect(aviso.explicacao).toContain(O_QUE_FAZER);
  });

  it('no lote, na dica da linha do short', async () => {
    const short = { id: 's1', numero: 1, titulo: 'Trecho um', duracao_seg: 30, status: 'renderizado', arquivo_short_path: 'a.mp4', saiu_sem_palco: 'video' } as ShortDoLote;
    tela = await montarDialogo(
      <PublicarEmLoteModal open onClose={vi.fn()} shorts={[short]} plataformasIniciais={['youtube_shorts']} />,
      clienteSemRede(() => undefined),
    );
    const dicas = tela.achar((n) => n.nodeName === 'SPAN' && (n.getAttribute('title') ?? '').includes(O_QUE_FAZER));
    expect(dicas).toHaveLength(1);
  });
});
