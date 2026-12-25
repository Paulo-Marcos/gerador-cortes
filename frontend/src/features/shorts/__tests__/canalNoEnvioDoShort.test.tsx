import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { PainelPublicacao } from '../PainelPublicacao';
import { PublicarEmLoteModal } from '../PublicarEmLoteModal';
import type { ShortSugerido } from '../shortsApi';

// RN-31 nas duas telas de publicar short: dizem o canal de destino e, trocado ele, não enviam.
// A rede é de mentira: responde a lista de canais e anota o que foi enviado.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = { ativo: 'a', enviados: [] as string[] };
  const canais = () => ({ ativo: estado.ativo, canais: ['a', 'b'].map((id) => ({ id, nome: `Canal ${id.toUpperCase()}`, handle: '', ativo: id === estado.ativo })) });
  globalThis.fetch = (async (pedido: Request) => {
    if (pedido.method === 'POST') {
      estado.enviados.push(pedido.url);
      return new Response('{"itens":[],"raias":[]}', { status: 200 });
    }
    if (/\/channels\/?$/.test(pedido.url)) return new Response(JSON.stringify(canais()), { status: 200 });
    return new Promise<Response>(() => {});
  }) as typeof fetch;
  return estado;
});
vi.mock('@/upgrade/useGavetaDaFila', () => ({ pedirGavetaDaFila: () => undefined }));
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));

const short = { id: 's1', numero: 1, titulo: 'Trecho um', status: 'renderizado', arquivo_short_path: 's1.mp4', duracao_seg: 30 } as unknown as ShortSugerido;
const pacote = { plataforma: 'youtube_shorts', rotulo: 'YouTube Shorts', modo: 'api', avisos: [], titulo: 'T', titulo_visivel: 'T' };

let tela: Tela;
beforeEach(() => Object.assign(h, { ativo: 'a', enviados: [] }));
afterEach(async () => {
  await tela.limpar();
});

const TELAS = [
  ['o painel do short', 'publicar', async () => {
    tela = await montarDialogo(
      <PainelPublicacao short={short} corteId="c1" onEscreverPost={vi.fn()} onEscolherCapa={vi.fn()} />,
      clienteSemRede((qc) => qc.setQueryData(['shorts', 'publicacao', 's1'], { pacotes: [pacote] })),
    );
  }],
  ['o lote de shorts', 'Publicar 1 envio', async () => {
    tela = await montarDialogo(
      <PublicarEmLoteModal open onClose={vi.fn()} shorts={[short]} publicacoes={[]} selecaoInicial={['s1']} plataformasIniciais={['youtube_shorts']} />,
      clienteSemRede((qc) => qc.setQueryData(['shorts', 'lote'], { lote: null })),
    );
    await tela.disparar(tela.achar((n) => n.nodeName === 'BUTTON' && n.props['aria-label'] === 'Agora')[0], 'onClick');
  }],
] as const;

describe.each(TELAS)('%s', (_nome, botao, abrir) => {
  const clicar = async () => {
    await tela.disparar(tela.botao(botao), 'onClick');
    await assentar();
    await assentar();
  };
  const publicacoes = () => h.enviados.filter((url) => /\/publicar\/|\/shorts\/lote$/.test(url));

  it('com o canal de sempre, envia', async () => {
    await abrir();
    await assentar();
    expect(tela.texto()).toContain('Canal de destino: Canal A');
    await clicar();
    expect(publicacoes()).toHaveLength(1);
  });

  it('com o canal trocado, não envia, diz por quê e mostra o novo; o segundo clique envia', async () => {
    await abrir();
    await assentar();
    h.ativo = 'b';
    await clicar();
    expect(publicacoes()).toEqual([]);
    expect(tela.texto()).toContain('O canal ativo agora é Canal B');
    expect(tela.texto()).toContain('Canal de destino: Canal B');
    await clicar();
    expect(publicacoes()).toHaveLength(1);
  });
});
