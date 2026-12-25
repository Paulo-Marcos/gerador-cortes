import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import type { StatusExportCorte } from '@/types/models';
import { PublicarTiktokModal } from '../PublicarTiktokModal';

// RN-31 no TikTok horizontal: a janela diz o canal, e o clique, no lote ou num corte só,
// confere se ele ainda é o ativo antes de o robô sair.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = { ativo: 'a' as string | null, listaCai: false, pedidos: [] as string[] };
  globalThis.fetch = (async (pedido: Request) => {
    if (pedido.method === 'POST') {
      // Montar a agenda do lote também é um POST, e não envia nada.
      if (/\/(lote|assistido)$/.test(pedido.url)) estado.pedidos.push(pedido.url);
      return new Response('{"raias":[],"resumo":"ok"}', { status: 200 });
    }
    if (!/\/(canais|channels)\/?$/.test(pedido.url)) return new Promise<Response>(() => {});
    if (estado.listaCai) return new Response('{"detail":"caiu"}', { status: 500 });
    const canais = ['a', 'b'].map((id) => ({ id, nome: `Canal ${id.toUpperCase()}`, handle: '', ativo: id === estado.ativo }));
    return new Response(JSON.stringify({ ativo: estado.ativo ?? '', canais }), { status: 200 });
  }) as typeof fetch;
  return estado;
});

vi.mock('@/upgrade/useGavetaDaFila', () => ({ pedirGavetaDaFila: () => undefined }));
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../useHorarioSugerido', () => ({ useDataDoAvulso: () => ['', () => {}, () => {}] }));

const corte = { corte_id: 'c1', numero: 1, titulo: 'Corte 1', tiktok_publicado_em: null, video_pronto: true, thumbnail_path: null } as unknown as StatusExportCorte;

let tela: Tela;
beforeEach(async () => {
  Object.assign(h, { ativo: 'a', listaCai: false, pedidos: [] });
  tela = await montarDialogo(
    <PublicarTiktokModal open onClose={vi.fn()} projetoId="p1" cortes={[corte]} />,
    clienteSemRede((qc) => qc.setQueryData(['shorts', 'lote'], { lote: null })),
  );
  await assentar();
  await tela.disparar(tela.achar((n) => n.nodeName === 'BUTTON' && n.props['aria-label'] === 'Agora')[0], 'onClick');
});
afterEach(() => tela.limpar());

const clicar = async (rotulo: string) => {
  await tela.disparar(tela.botao(rotulo), 'onClick');
  await assentar();
  await assentar();
};

it('a janela diz em que canal vai sair', () => {
  expect(tela.texto()).toContain('Canal de destino: Canal A');
});

const ENVIOS = [
  ['no lote', 'Subir todos (1)', '/shorts/lote'],
  ['num corte só', 'Publicar com o robô', '/tiktok-horizontal/assistido'],
] as const;

it.each(ENVIOS)('%s, com o mesmo canal, envia', async (_onde, rotulo, rota) => {
  await clicar(rotulo);
  expect(h.pedidos.map((url) => url.endsWith(rota))).toEqual([true]);
});

it.each(ENVIOS)('%s, canal trocado: não envia, diz o novo, e o segundo clique envia', async (_onde, rotulo) => {
  h.ativo = 'b';
  await clicar(rotulo);
  expect(h.pedidos).toEqual([]);
  expect(tela.texto()).toContain('O canal ativo agora é Canal B. Nada foi enviado');
  expect(tela.texto()).toContain('Canal de destino: Canal B');

  await clicar(rotulo);
  expect(h.pedidos).toHaveLength(1);
});

it.each(ENVIOS)('%s, sem conseguir confirmar o canal, não envia', async (_onde, rotulo) => {
  h.listaCai = true;
  await clicar(rotulo);
  expect(h.pedidos).toEqual([]);
  expect(tela.texto()).toContain('Não consegui confirmar o canal');
});
