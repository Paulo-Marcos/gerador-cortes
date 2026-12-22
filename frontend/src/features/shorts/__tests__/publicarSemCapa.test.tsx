import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { campo, clienteSemRede, marcar, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { ErroDaApi } from '@/shared/api';
import { PainelPublicacao } from '../PainelPublicacao';
import { PublicarEmLoteModal } from '../PublicarEmLoteModal';
import { recusadoSemCapa } from '../semCapa';
import type { ShortSugerido } from '../shortsApi';

// RN-51: sem capa o backend recusa; a tela diz por quê e o clique em "Publicar sem capa"
// manda o mesmo envio com a escolha. A rede é de mentira: anota o pedido e recusa sem ela.

const MOTIVO = 'Este short não tem capa e não foi para o YouTube.';
const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = { pedidos: [] as { url: string; corpo: Record<string, unknown> | null }[], falha: null as object | null };
  globalThis.fetch = (async (pedido: Request) => {
    if (pedido.method !== 'POST') return new Promise<Response>(() => {});
    const texto = await pedido.text();
    const corpo = texto ? JSON.parse(texto) : null;
    estado.pedidos.push({ url: pedido.url, corpo });
    const forcado = pedido.url.includes('sem_capa=true') || corpo?.sem_capa === true;
    if (estado.falha && !forcado) return new Response(JSON.stringify(estado.falha), { status: 400 });
    return new Response('{"itens":[],"raias":[]}', { status: 200 });
  }) as typeof fetch;
  return estado;
});

vi.mock('@/upgrade/useGavetaDaFila', () => ({ pedirGavetaDaFila: () => undefined }));
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));

const short = { id: 's1', numero: 1, titulo: 'Trecho um', status: 'renderizado', arquivo_short_path: 's1.mp4', duracao_seg: 30 } as unknown as ShortSugerido;
const pacote = { plataforma: 'youtube_shorts', rotulo: 'YouTube Shorts', modo: 'api', avisos: [], titulo: 'T', titulo_visivel: 'T' };

let tela: Tela;
beforeEach(() => {
  h.pedidos = [];
  h.falha = { detail: MOTIVO, codigo: 'sem_capa' };
});
afterEach(async () => {
  await tela?.limpar();
});

const publicacoes = () => h.pedidos.filter((p) => p.url.includes('/publicar/'));
const botoes = (rotulo: string) => tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent.trim() === rotulo);
const clicar = async (rotulo: string) => {
  await tela.disparar(tela.botao(rotulo), 'onClick');
  await assentar();
};

describe('o short avulso sem capa', () => {
  const abrir = async () => {
    tela = await montarDialogo(
      <PainelPublicacao short={short} corteId="c1" onEscreverPost={vi.fn()} onEscolherCapa={vi.fn()} />,
      clienteSemRede((qc) => qc.setQueryData(['shorts', 'publicacao', 's1'], { pacotes: [pacote] })),
    );
  };

  it('mostra por que travou e publica no clique em "Publicar sem capa"', async () => {
    await abrir();
    expect(botoes('Publicar sem capa')).toHaveLength(0);

    await clicar('publicar');
    expect(tela.texto()).toContain(MOTIVO);
    expect(publicacoes()).toHaveLength(1);
    expect(publicacoes()[0].url).not.toContain('sem_capa');

    await clicar('Publicar sem capa');
    expect(publicacoes()).toHaveLength(2);
    expect(publicacoes()[1].url).toMatch(/\/shorts\/s1\/publicar\/youtube_shorts\?sem_capa=true$/);
    expect(tela.texto()).not.toContain(MOTIVO);
  });

  it('outra falha não oferece publicar sem capa', async () => {
    h.falha = { detail: 'a sessão expirou' };
    await abrir();
    await clicar('publicar');
    expect(tela.texto()).toContain('a sessão expirou');
    expect(botoes('Publicar sem capa')).toHaveLength(0);
  });
});

describe('o lote de shorts', () => {
  const abrir = async (plataformas: string[]) => {
    tela = await montarDialogo(
      <PublicarEmLoteModal open onClose={vi.fn()} shorts={[short]} publicacoes={[]} selecaoInicial={['s1']} plataformasIniciais={plataformas} />,
      clienteSemRede((qc) => qc.setQueryData(['shorts', 'lote'], { lote: null })),
    );
    const agora = tela.achar((n) => n.nodeName === 'BUTTON' && n.props['aria-label'] === 'Agora')[0];
    await tela.disparar(agora, 'onClick');
  };
  const lote = () => h.pedidos.filter((p) => p.url.endsWith('/shorts/lote')).map((p) => p.corpo);

  it('nasce desligado, e o pedido vai sem a escolha', async () => {
    h.falha = null;
    await abrir(['youtube_shorts']);
    expect(campo(tela, 'sem_capa').props.checked).toBe(false);
    await clicar('Publicar 1 envio');
    expect(lote()).toHaveLength(1);
    expect(lote()[0]).not.toHaveProperty('sem_capa');
  });

  it.each(['youtube_shorts', 'tiktok'])('ligado, o lote do %s leva a escolha', async (plataforma) => {
    await abrir([plataforma]);
    await marcar(tela, 'sem_capa', true);
    await clicar('Publicar 1 envio');
    expect(lote()).toEqual([expect.objectContaining({ sem_capa: true, plataformas: [plataforma] })]);
  });

  it('só com o Instagram, a opção não aparece', async () => {
    await abrir(['instagram_reels']);
    expect(campo(tela, 'sem_capa')).toBeUndefined();
  });

  it('ligado e depois só Instagram, a escolha escondida não vale', async () => {
    h.falha = null;
    await abrir(['youtube_shorts', 'instagram_reels']);
    await marcar(tela, 'sem_capa', true);
    await tela.disparar(tela.achar((n) => n.nodeName === 'BUTTON' && n.props['aria-label'] === 'YouTube Shorts')[0], 'onClick');
    await clicar('Publicar 1 envio');
    expect(lote()[0]).not.toHaveProperty('sem_capa');
  });
});

describe('recusadoSemCapa', () => {
  it('reconhece pelo código, e não pelo texto', () => {
    expect(recusadoSemCapa(new ErroDaApi(400, '{"detail":"x","codigo":"sem_capa"}', ''))).toBe(true);
    expect(recusadoSemCapa(new ErroDaApi(400, '{"detail":"falta a capa"}', ''))).toBe(false);
    expect(recusadoSemCapa(new ErroDaApi(502, '<html>', ''))).toBe(false);
    expect(recusadoSemCapa(new Error('sem_capa'))).toBe(false);
  });
});
