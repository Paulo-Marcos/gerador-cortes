import { afterEach, describe, expect, it, vi } from 'vitest';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { DefinirPalcoModal } from '../DefinirPalcoModal';
import type { PlanoDesenhavel, ShortSugerido } from '../shortsApi';

// O modal tem de dizer qual arranjo está EM USO, e quem sabe é o plano: num trecho
// que herda o palco do corte, o campo do short vem vazio. Sem isso, clicar de novo
// em "Pessoa em janela" apagaria o tamanho que o operador ajustou para ela.

// Nada de rede: um teste de tela nunca fala com um backend que esteja de pé.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../PalcoPrevia', () => ({ PalcoPrevia: () => null }));
vi.mock('../LegendaPrevia', async (original) => ({
  ...(await original<typeof import('../LegendaPrevia')>()),
  LegendaArrastavel: () => null,
}));
vi.mock('../AmostrasDeFonte', () => ({ AmostrasDeFonte: () => null }));
vi.mock('../PalcoDoCorte', () => ({ PalcoDoCorte: () => null }));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: () => null, FundosDoLimpo: () => null }));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({ PalcoDoTipoNoModal: () => null }));

const JANELA = { x: 90, y: 400, w: 900, h: 900 };

const short = {
  id: 's1',
  numero: 1,
  titulo: 'Trecho um',
  inicio_seg: 0,
  fim_seg: 30,
  duracao_seg: 30,
  segmentos: [],
  ajustes_palco: { pessoa: JANELA },
  recortes_palco: {},
  palco_preset: '',
  moldura: 'palco',
  // Vazio de propósito: o arranjo vem herdado, e só o plano o conhece.
  arranjo_palco: '',
  fundo_editorial: '',
  legenda_cor: '',
  legenda_fonte: '',
} as unknown as ShortSugerido;

const planoCom = (arranjo: string) =>
  ({
    arranjo,
    arranjos: [
      { chave: 'cheia', nome: 'Tela cheia', porque: 'p', possivel: true, impedimento: '' },
      { chave: 'pessoa_em_janela', nome: 'Pessoa em janela', porque: 'p', possivel: true, impedimento: '' },
    ],
    // Sem região o modal não desenha o espelho do vídeo, que pediria um canvas.
    regioes: {},
    recortes: [],
    slots: { pessoa: JANELA },
    ajustados: ['pessoa'],
  }) as unknown as PlanoDesenhavel;

describe('clicar em "Pessoa em janela" no modal do palco', () => {
  let tela: Tela | undefined;
  afterEach(async () => {
    await tela?.limpar();
    tela = undefined;
  });

  const clicarCom = async (arranjoEmUso: string) => {
    const aplicou = vi.fn();
    tela = await montarDialogo(
      <DefinirPalcoModal
        open
        onClose={() => undefined}
        short={short}
        corteId="c1"
        plano={planoCom(arranjoEmUso)}
        fonte={{ largura: 1920, altura: 1080 }}
        video={{ current: null }}
        ocupado={false}
        tempoAtualSeg={0}
        onAplicar={aplicou}
      />,
      clienteSemRede((qc) => qc.setQueryData(['layout-presets', 'palco_short'], [])),
    );
    const [opcao] = tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent.startsWith('Pessoa em janela'));
    await tela.disparar(opcao, 'onClick');
    return aplicou;
  };

  it('já em uso, preserva o tamanho ajustado para ela', async () => {
    expect(await clicarCom('pessoa_em_janela')).toHaveBeenCalledExactlyOnceWith({
      arranjo_palco: 'pessoa_em_janela',
    });
  });

  it('vindo de outro arranjo, larga o tamanho que era dele', async () => {
    expect(await clicarCom('cheia')).toHaveBeenCalledExactlyOnceWith({
      arranjo_palco: 'pessoa_em_janela',
      ajustes_palco: {},
    });
  });
});
