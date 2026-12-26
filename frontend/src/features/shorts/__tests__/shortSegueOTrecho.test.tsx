import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { AvisoDoTrecho } from '../AvisoDoTrecho';
import { paraOLote } from '../centralProntos';
import { PainelPublicacao } from '../PainelPublicacao';
import { PublicarEmLoteModal } from '../PublicarEmLoteModal';
import type { ShortPronto, ShortSugerido } from '../shortsApi';
import { useEdicaoDoShort } from '../useEdicaoDoShort';
import { useCriarShortManual } from '../useShortsDoCorte';

// RN-73: o short segue o trecho da live na troca do bruto. A tela diz em que bruto a janela
// foi marcada e avisa, sem travar, quando o vídeo pronto ainda mostra um trecho removido.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = { pedidos: [] as { metodo: string; url: string; corpo: Record<string, unknown> }[] };
  globalThis.fetch = (async (pedido: Request) => {
    if (pedido.method === 'GET') return new Promise<Response>(() => {});
    const texto = await pedido.text();
    estado.pedidos.push({ metodo: pedido.method, url: pedido.url, corpo: texto ? JSON.parse(texto) : {} });
    return new Response('{"short":{"id":"s1"},"itens":[],"raias":[]}', { status: 200 });
  }) as typeof fetch;
  return estado;
});
vi.mock('@/upgrade/useGavetaDaFila', () => ({ pedirGavetaDaFila: () => undefined }));
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));

const SEM_AVISO = { fora_do_corte: false, video_tem_removido: false, sem_registro: false };
const COM_REMOVIDO = { ...SEM_AVISO, video_tem_removido: true };
const FRASE = 'Este vídeo ainda mostra um trecho que saiu do corte.';
const pronto = (campos: object = {}) =>
  ({
    id: 's1',
    numero: 1,
    titulo: 'Trecho um',
    status: 'renderizado',
    arquivo_short_path: 's1.mp4',
    duracao_seg: 30,
    inicio_seg: 40,
    fim_seg: 60,
    segmentos: [],
    bruto_da_janela: 'velho.mkv',
    aviso_do_trecho: COM_REMOVIDO,
    ...campos,
  }) as unknown as ShortSugerido;

let tela: Tela;
beforeEach(() => {
  h.pedidos = [];
});
afterEach(async () => {
  await tela?.limpar();
});

describe('o aviso do trecho', () => {
  const html = (aviso: object | null) => renderToStaticMarkup(<AvisoDoTrecho aviso={aviso as never} />);

  it('cala quando não há o que dizer', () => {
    expect(html(null)).toBe('');
    expect(html(SEM_AVISO)).toBe('');
  });

  it('diz o que houve em cada caso', () => {
    expect(html(COM_REMOVIDO)).toContain(FRASE);
    expect(html({ ...SEM_AVISO, fora_do_corte: true })).toContain('O trecho deste short saiu do corte.');
    expect(html({ ...SEM_AVISO, sem_registro: true })).toContain('Confira o trecho deste short.');
  });
});

describe('na hora de publicar', () => {
  it('o avulso avisa e o botão segue publicando', async () => {
    const pacote = { plataforma: 'youtube_shorts', rotulo: 'YouTube Shorts', modo: 'api', avisos: [], titulo: 'T', titulo_visivel: 'T' };
    tela = await montarDialogo(
      <PainelPublicacao short={pronto()} corteId="c1" onEscreverPost={vi.fn()} onEscolherCapa={vi.fn()} />,
      clienteSemRede((qc) => {
        qc.setQueryData(['shorts', 'publicacao', 's1'], { pacotes: [pacote] });
      }),
    );
    expect(tela.texto()).toContain(FRASE);
    await tela.disparar(tela.botao('publicar'), 'onClick');
    await assentar();
    expect(h.pedidos.filter((p) => p.url.includes('/publicar/'))).toHaveLength(1);
  });

  it('o lote avisa na linha do short, e dá para escolher', async () => {
    const shorts = paraOLote([
      pronto({ corte_numero: 1 }),
      pronto({ id: 's2', corte_numero: 1, aviso_do_trecho: null }),
    ] as unknown as ShortPronto[]);
    tela = await montarDialogo(
      <PublicarEmLoteModal open onClose={vi.fn()} shorts={shorts} plataformasIniciais={['youtube_shorts']} />,
      clienteSemRede(() => undefined),
    );
    expect(tela.texto().split(FRASE)).toHaveLength(2);
    const linha = () => tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent.includes(FRASE))[0];
    await tela.disparar(linha(), 'onClick');
    expect(linha().getAttribute('aria-pressed')).toBe('true');
  });
});

describe('a janela viaja com o bruto em que foi marcada', () => {
  function Mesa({ short }: { short: ShortSugerido }) {
    const edicao = useEdicaoDoShort('c1', [short]);
    const criar = useCriarShortManual('c1');
    return (
      <>
        <button type="button" onClick={() => edicao.gravar('s1', { inicio_seg: 45 })}>borda</button>
        <button type="button" onClick={() => edicao.gravar('s1', { foco_x: 0.4 })}>foco</button>
        <button type="button" onClick={edicao.desfazer}>desfazer</button>
        <button type="button" onClick={() => criar.mutate({ inicio_seg: 5, fim_seg: 9 })}>criar</button>
      </>
    );
  }
  const clicar = async (rotulo: string) => {
    await tela.disparar(tela.botao(rotulo), 'onClick');
    await assentar();
  };
  const montar = async () => {
    tela = await montarDialogo(
      <Mesa short={pronto()} />,
      clienteSemRede((qc) => qc.setQueryData(['shorts', 'fires'], { fires: [{ corte_id: 'c1', bruto: 'velho.mkv' }] })),
    );
  };

  it('na borda, no Ctrl+Z e no trecho novo; o que não é janela vai sem ele', async () => {
    await montar();
    await clicar('borda');
    await clicar('desfazer');
    await clicar('foco');
    await clicar('criar');
    expect(h.pedidos.map((p) => p.corpo)).toEqual([
      { inicio_seg: 45, bruto_da_janela: 'velho.mkv' },
      { inicio_seg: 40, bruto_da_janela: 'velho.mkv' },
      { foco_x: 0.4 },
      { titulo: '', inicio_seg: 5, fim_seg: 9, bruto_da_janela: 'velho.mkv' },
    ]);
  });
});
