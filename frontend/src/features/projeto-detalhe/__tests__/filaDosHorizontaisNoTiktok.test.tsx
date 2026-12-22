import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { StatusExportCorte } from '@/types/models';

/**
 * O horizontal tem a própria fila no TikTok (RN-29): o envio de um corte só e o
 * lote pedem a agenda no destino `tiktok_horizontal`, nunca no dos shorts.
 */
const CORTE = { corte_id: 'c1', numero: 1, titulo: 'Corte 1' } as StatusExportCorte;

describe('a agenda dos horizontais no TikTok', () => {
  let pedidos: Request[] = [];

  beforeEach(() => {
    pedidos = [];
    vi.resetModules();
    vi.stubEnv('VITE_API_URL', 'http://api.test/api');
    vi.stubGlobal(
      'fetch',
      vi.fn(async (pedido: Request) => {
        pedidos.push(pedido);
        const plataforma = 'tiktok_horizontal';
        const itens = [{ alvo_tipo: 'corte', alvo_id: 'avulso', plataforma, agendar_para: '2030-01-07T14:30', intensidade: 'medio', motivo: '' }];
        return new Response(JSON.stringify({ itens }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }),
    );
  });

  afterEach(() => {
    vi.doUnmock('../useHorarioSugerido');
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it('a sugestão do avulso é a próxima vaga da fila dos horizontais', async () => {
    const { proximoHorarioLivre } = await import('../useHorarioSugerido');

    expect(await proximoHorarioLivre('tiktok_horizontal')).toBe('2030-01-07T14:30');
    expect(await pedidos[0].json()).toEqual({
      alvos: ['corte:avulso'],
      plataformas: ['tiktok_horizontal'],
    });
  });

  it('o modal dos horizontais pede a data avulsa na fila deles', async () => {
    const pedidas: string[] = [];
    vi.doMock('../useHorarioSugerido', () => ({
      useDataDoAvulso: (plataforma: string) => {
        pedidas.push(plataforma);
        return ['', () => {}, () => {}];
      },
    }));
    const { PublicarTiktokModal } = await import('../PublicarTiktokModal');

    renderToStaticMarkup(
      <QueryClientProvider client={new QueryClient()}>
        <PublicarTiktokModal open onClose={() => {}} projetoId="p1" cortes={[CORTE]} />
      </QueryClientProvider>,
    );

    expect(new Set(pedidas)).toEqual(new Set(['tiktok_horizontal']));
  });
});
