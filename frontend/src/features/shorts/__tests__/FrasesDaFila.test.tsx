import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { EnviarAoYoutubeDialog } from '@/features/projeto-detalhe/DialogosDaLinha';
import { PublicarMassaModal } from '@/features/projeto-detalhe/PublicarMassaModal';
import type { StatusExportCorte } from '@/types/models';
import { FILAS_KEY, FrasesDaFila } from '../FrasesDaFila';
import type { FilaDoDestino } from '../loteApi';
import { agendaKey } from '../useAgendaDoLote';

/**
 * RN-84. O ritmo que sobe nunca é silencioso: a frase do backend aparece onde se
 * agenda, nos lotes e no envio de um vídeo só.
 */
const GRANDE: FilaDoDestino = {
  plataforma: 'tiktok',
  grande: true,
  frase: '36 na fila, até qua 16/01. Fila grande: até 5 por dia até voltar ao normal (3 por dia).',
};
const CORTE = { corte_id: 'c1', numero: 1, titulo: 'Corte 1' } as StatusExportCorte;

function desenhar(tela: ReactElement, plataforma: string, entrando: number) {
  const cliente = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  cliente.setQueryData([...FILAS_KEY, [plataforma], entrando], {
    filas: [{ ...GRANDE, plataforma }],
  });
  cliente.setQueryData(agendaKey(['corte:c1'], [plataforma]), {
    itens: [
      {
        alvo_tipo: 'corte',
        alvo_id: 'c1',
        plataforma,
        agendar_para: '2030-01-07T15:20',
        intensidade: 'forte',
        motivo: '',
      },
    ],
    filas: [{ ...GRANDE, plataforma }],
  });
  return renderToStaticMarkup(<QueryClientProvider client={cliente}>{tela}</QueryClientProvider>);
}

describe('a frase da fila', () => {
  it('diz a rede e a situação, e some sem fila nenhuma', () => {
    const html = renderToStaticMarkup(<FrasesDaFila filas={[GRANDE]} />);

    expect(html).toContain('TikTok');
    expect(html).toContain(GRANDE.frase);
    expect(renderToStaticMarkup(<FrasesDaFila filas={[]} />)).toBe('');
  });

  it('aparece no lote do YouTube longo, junto da agenda', () => {
    const html = desenhar(
      <PublicarMassaModal open onClose={() => {}} projetoId="p1" cortesProntos={[CORTE]} />,
      'youtube',
      1,
    );

    expect(html).toContain('seg 07/01 · 15:20');
    expect(html).toContain('Fila grande: até 5 por dia');
    expect(html).not.toContain('a partir do último já marcado');
  });

  it.each([
    ['2030-01-07T15:20', true],
    ['', false],
  ])('no envio de um corte ao YouTube, com a data %j: %s', (agendarEm, aparece) => {
    const html = desenhar(
      <EnviarAoYoutubeDialog
        corte={CORTE}
        canal={undefined}
        capa={undefined}
        agendarEm={agendarEm}
        setAgendarEm={() => {}}
        aoFechar={() => {}}
        aoEnviar={() => {}}
      />,
      'youtube',
      1,
    );

    expect(html.includes('Fila grande')).toBe(aparece);
  });
});

describe('o pedido', () => {
  beforeEach(() => {
    vi.resetModules();
    vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  });
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it('do lote é um só: a agenda já traz a fila de cada rede', async () => {
    const pedidos: Request[] = [];
    vi.stubGlobal('fetch', async (pedido: Request) => {
      pedidos.push(pedido);
      return new Response(JSON.stringify({ itens: [], filas: [GRANDE] }), {
        headers: { 'Content-Type': 'application/json' },
      });
    });
    const { loteApi } = await import('../loteApi');

    const { filas } = await loteApi.preverAgendaComFilas(['short:s1'], ['tiktok']);

    expect(filas).toEqual([GRANDE]);
    expect(pedidos.map((p) => new URL(p.url).pathname)).toEqual(['/api/shorts/lote/agenda']);
    expect(await pedidos[0].json()).toEqual({
      alvos: ['short:s1'],
      plataformas: ['tiktok'],
      com_filas: true,
    });
  });

  it('leva todas as redes e quantos estão entrando', async () => {
    const urls: string[] = [];
    vi.stubGlobal('fetch', async (pedido: Request) => {
      urls.push(pedido.url);
      return new Response(JSON.stringify({ filas: [] }), {
        headers: { 'Content-Type': 'application/json' },
      });
    });
    const { loteApi } = await import('../loteApi');

    await loteApi.verFilas(['tiktok', 'instagram_reels'], 6);

    const url = new URL(urls[0]);
    expect(url.pathname).toBe('/api/shorts/lote/filas');
    expect(url.searchParams.getAll('plataformas')).toEqual(['tiktok', 'instagram_reels']);
    expect(url.searchParams.get('entrando')).toBe('6');
  });
});
