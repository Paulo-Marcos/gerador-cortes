import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import type { StatusExportCorte } from '@/types/models';
import { PublicarTiktokModal } from '../PublicarTiktokModal';

// RN-84: na tela, o segundo corte sai com outra hora mesmo com o primeiro ainda subindo.
const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const vagas = ['2030-01-07T16:00', '2030-01-07T19:00', '2030-01-07T22:00'];
  const envios: { url: string; corpo: { agendar_para?: string } }[] = [];
  const agendas: string[][] = [];
  const terminar: (() => void)[] = [];
  globalThis.fetch = (async (pedido: Request) => {
    if (pedido.method !== 'POST') return new Promise<Response>(() => {});
    const corpo = JSON.parse((await pedido.text()) || '{}');
    if (pedido.url.endsWith('/lote/agenda')) {
      agendas.push(corpo.alvos);
      const itens = (corpo.alvos as string[]).map((_, n) => ({ agendar_para: vagas[n], plataforma: 'tiktok_horizontal' }));
      return new Response(JSON.stringify({ itens, filas: [] }), { status: 200 });
    }
    envios.push({ url: pedido.url, corpo });
    // O robô leva minutos: o envio só acaba quando o teste manda.
    return new Promise<Response>((ok) => {
      terminar.push(() => ok(new Response('{"publicado":true,"resumo":"ok"}', { status: 200 })));
    });
  }) as typeof fetch;
  return { vagas, envios, agendas, terminar };
});
vi.mock('@/upgrade/useGavetaDaFila', () => ({ pedirGavetaDaFila: () => undefined }));
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));

const corte = (id: string, numero: number) =>
  ({ corte_id: id, numero, titulo: `Corte ${numero}`, tiktok_publicado_em: null, video_pronto: true, thumbnail_path: null }) as unknown as StatusExportCorte;

let tela: Tela;
beforeEach(async () => {
  h.envios.length = h.agendas.length = h.terminar.length = 0;
  tela = await montarDialogo(
    <PublicarTiktokModal open onClose={vi.fn()} projetoId="p1" cortes={[corte('c1', 1), corte('c2', 2)]} />,
    clienteSemRede((qc) => qc.setQueryData(['shorts', 'lote'], { lote: null })),
  );
  await assentar();
});
afterEach(() => tela.limpar());

const robos = () => tela.achar((n) => n.nodeName === 'BUTTON' && (n.textContent ?? '').includes('Publicar com o robô'));

it('dois cortes seguidos levam horas diferentes, com o primeiro ainda subindo', async () => {
  await tela.disparar(robos()[0], 'onClick');
  await assentar();
  await tela.disparar(robos()[0], 'onClick'); // o do primeiro agora diz "subindo…"
  await assentar();

  expect(h.envios.map((e) => e.url.match(/corte\/(\w+)\//)?.[1])).toEqual(['c1', 'c2']);
  expect(h.envios.map((e) => e.corpo.agendar_para)).toEqual(h.vagas.slice(0, 2));
});

it('o avulso que termina refaz a agenda do lote, que propunha a hora dele', async () => {
  const doLote = () => h.agendas.filter((alvos) => alvos.includes('corte:c2')).length;
  await tela.disparar(robos()[0], 'onClick');
  await assentar();
  const antes = doLote();

  h.terminar[0]();
  await assentar();

  expect(antes).toBeGreaterThan(0);
  expect(doLote()).toBeGreaterThan(antes);
});
