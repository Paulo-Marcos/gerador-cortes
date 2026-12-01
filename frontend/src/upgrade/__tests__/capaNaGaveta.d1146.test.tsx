import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { LOTE_KEY } from '@/features/shorts/useLotePublicacao';
import { VIDEOS_BASE } from '@/lib/api';
import type { JobEstado, QueueJob } from '@/shared/filaGlobal/useWorkbenchQueue';

// D-1146 (DIRECAO §7.11): a linha de "Agora" leva a capa do corte. O backend manda o
// `thumbnail_path` no job da fila global; a fila o resolve em URL como o resto do app
// (`resolveThumbUrl`) e a gaveta o desenha com a `Miniatura`. Sem capa, o desenho vazio.

const h = vi.hoisted(() => ({ jobs: [] as unknown[], grupos: [] as unknown[] }));

vi.mock('@/shared/filaGlobal/useWorkbenchQueue', async (importarOriginal) => ({
  ...(await importarOriginal<typeof import('@/shared/filaGlobal/useWorkbenchQueue')>()),
  useWorkbenchQueue: () => ({ jobs: h.jobs, grupos: h.grupos, cancelJob: vi.fn(), removeJob: vi.fn() }),
}));

import { agruparFila, jobDeRemoto, mesclarFila } from '@/shared/filaGlobal/useWorkbenchQueue';
import { GavetaDaFila } from '../GavetaDaFila';

const REMOTO = {
  id: 'render:c7',
  tipo: 'render',
  familia: 'midia' as const,
  rotulo_tipo: 'render',
  corte_id: 'c7',
  projeto_id: 'p1',
  corte_numero: 7,
  projeto_titulo: 'LIVE 265',
  estado: 'rodando' as JobEstado,
  progresso: 40,
  etapa: 'overlay 2/7',
  erro: '',
  thumbnail_path: 'cortes/c7/thumb.jpg',
};

const CAPA = `${VIDEOS_BASE}/p1/cortes/c7/thumb.jpg`;

describe('o job da fila traz a capa do corte', () => {
  it('o thumbnail_path vira a URL da capa', () => {
    expect(jobDeRemoto(REMOTO, 1).capa).toBe(CAPA);
  });

  it('sem capa (ou job do projeto inteiro), nada', () => {
    expect(jobDeRemoto({ ...REMOTO, thumbnail_path: null }, 1).capa).toBeNull();
  });

  it('a capa que chega num poll fica no job da fila', () => {
    const { jobs } = mesclarFila({ jobs: [], dispensados: [] }, [REMOTO], 1);
    expect(jobs[0].capa).toBe(CAPA);
  });
});

function desenhar(jobs: QueueJob[]) {
  h.jobs = jobs;
  h.grupos = agruparFila(jobs);
  const cliente = new QueryClient();
  cliente.setQueryData(LOTE_KEY, { lote: null });
  return renderToStaticMarkup(
    <QueryClientProvider client={cliente}>
      <GavetaDaFila aberta aoFechar={() => {}} aoAbrirTelaCheia={() => {}} />
    </QueryClientProvider>,
  );
}

const secao = (html: string, nome: string) =>
  html.match(new RegExp(`<section aria-label="${nome}".*?</section>`, 's'))?.[0] ?? '';

describe('a linha de Agora mostra a capa (§7.11)', () => {
  it('com capa, a Miniatura 16:9 desenha a imagem do corte', () => {
    const agora = secao(desenhar([jobDeRemoto(REMOTO, 1)]), 'Agora');
    expect(agora).toContain('data-proporcao="16/9"');
    expect(agora).toContain(`src="${CAPA}"`);
  });

  it('sem capa, o desenho vazio ocupa o mesmo lugar', () => {
    const agora = secao(desenhar([jobDeRemoto({ ...REMOTO, thumbnail_path: null }, 1)]), 'Agora');
    expect(agora).toContain('data-proporcao="16/9"');
    expect(agora).toContain('data-sem-capa');
  });

  it('a capa é só de Agora: quem espera não a mostra', () => {
    const esperando = secao(desenhar([jobDeRemoto({ ...REMOTO, estado: 'aguardando' }, 1)]), 'Esperando');
    expect(esperando).toContain('265');
    expect(esperando).not.toContain('data-proporcao');
  });
});
