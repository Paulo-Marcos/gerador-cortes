import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, marcar, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import type { StatusExportCorte } from '@/types/models';
import { PublicarTiktokModal } from '../PublicarTiktokModal';

// RN-51 no TikTok horizontal: a linha diz por que travou e o "Publicar sem capa" repete o
// MESMO gesto (robô ou pacote) com a escolha; o lote leva a escolha e o preparo pula.

const MOTIVO = 'Este corte não tem a capa vertical do TikTok e não foi para lá.';
const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = { pedidos: [] as { url: string; corpo: Record<string, unknown> }[], semCapa: ['c1'] };
  globalThis.fetch = (async (pedido: Request) => {
    if (pedido.method !== 'POST') return new Promise<Response>(() => {});
    const corpo = JSON.parse((await pedido.text()) || '{}');
    estado.pedidos.push({ url: pedido.url, corpo });
    if (estado.semCapa.some((id) => pedido.url.includes(`/corte/${id}/`)) && !corpo.sem_capa) {
      return new Response(
        JSON.stringify({ detail: 'Este corte não tem a capa vertical do TikTok e não foi para lá.', codigo: 'sem_capa' }),
        { status: 400 },
      );
    }
    return new Response('{"raias":[],"resumo":"ok"}', { status: 200 });
  }) as typeof fetch;
  return estado;
});

vi.mock('@/upgrade/useGavetaDaFila', () => ({ pedirGavetaDaFila: () => undefined }));
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../useHorarioSugerido', () => ({ useDataDoAvulso: () => ['', () => {}, () => {}] }));

const corte = (id: string, numero: number) =>
  ({ corte_id: id, numero, titulo: `Corte ${numero}`, tiktok_publicado_em: null, video_pronto: true, thumbnail_path: null }) as unknown as StatusExportCorte;

let tela: Tela;
beforeEach(() => {
  h.pedidos = [];
  h.semCapa = ['c1'];
  vi.stubGlobal('open', vi.fn());
});
afterEach(async () => {
  await tela.limpar();
  vi.unstubAllGlobals();
});

const abrir = async (cortes: StatusExportCorte[]) => {
  tela = await montarDialogo(
    <PublicarTiktokModal open onClose={vi.fn()} projetoId="p1" cortes={cortes} />,
    clienteSemRede((qc) => qc.setQueryData(['shorts', 'lote'], { lote: null })),
  );
};
const clicar = async (rotulo: string) => {
  await tela.disparar(tela.botao(rotulo), 'onClick');
  await assentar();
};
const pedidos = (fim: string) => h.pedidos.filter((p) => p.url.endsWith(fim));

describe('a linha do corte sem capa', () => {
  it.each([
    ['Publicar com o robô', '/assistido'],
    ['Só o pacote', '/staging'],
  ])('%s: mostra o motivo, e "Publicar sem capa" refaz o mesmo envio', async (rotulo, rota) => {
    await abrir([corte('c1', 1)]);
    await clicar(rotulo);
    expect(tela.texto()).toContain(MOTIVO);
    expect(pedidos(rota)[0].corpo).not.toHaveProperty('sem_capa');

    await clicar('Publicar sem capa');
    expect(pedidos(rota)).toHaveLength(2);
    expect(pedidos(rota)[1].corpo).toEqual({ ...pedidos(rota)[0].corpo, sem_capa: true });
    expect(tela.texto()).not.toContain(MOTIVO);
  });
});

describe('o lote do TikTok horizontal', () => {
  it('"Só preparar pacotes" pula o corte sem capa, prepara os outros e diz qual ficou', async () => {
    await abrir([corte('c1', 1), corte('c2', 2)]);
    await clicar('Só preparar pacotes');
    expect(pedidos('/staging').map((p) => p.url.match(/corte\/(\w+)\//)?.[1])).toEqual(['c1', 'c2']);
    expect(tela.texto()).toContain('Sem a capa vertical, ficou de fora: #1.');
  });

  it('com o interruptor ligado, prepara todos', async () => {
    await abrir([corte('c1', 1), corte('c2', 2)]);
    await marcar(tela, 'sem_capa', true);
    await clicar('Só preparar pacotes');
    expect(pedidos('/staging').map((p) => p.corpo.sem_capa)).toEqual([true, true]);
    expect(tela.texto()).not.toContain('de fora');
  });

  it.each([false, true])('"Subir todos" leva o interruptor (ligado: %s)', async (ligado) => {
    await abrir([corte('c1', 1)]);
    await tela.disparar(tela.achar((n) => n.nodeName === 'BUTTON' && n.props['aria-label'] === 'Agora')[0], 'onClick');
    if (ligado) await marcar(tela, 'sem_capa', true);
    await clicar('Subir todos (1)');
    expect(pedidos('/shorts/lote')).toHaveLength(1);
    expect(Boolean(pedidos('/shorts/lote')[0].corpo.sem_capa)).toBe(ligado);
  });
});
