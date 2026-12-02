import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { LOTE_KEY } from '@/features/shorts/useLotePublicacao';
import type { EstadoFila, JobEstado, QueueJob } from '@/shared/filaGlobal/useWorkbenchQueue';

// D-1262 (DIRECAO §7.11): o render que espera a vez fica em "Esperando", não em "Agora".
// O backend passou a publicar a espera no portão das vagas (fila pausada pela D-1145, vaga
// ocupada) como `aguardando`. Este teste prende a cadeia do lado da tela: o job que a pós
// registra como "rodando" no clique, o primeiro poll com o payload do backend, a gaveta.

const h = vi.hoisted(() => ({ jobs: [] as unknown[], grupos: [] as unknown[] }));

vi.mock('@/shared/filaGlobal/useWorkbenchQueue', async (importarOriginal) => ({
  ...(await importarOriginal<typeof import('@/shared/filaGlobal/useWorkbenchQueue')>()),
  useWorkbenchQueue: () => ({ jobs: h.jobs, grupos: h.grupos, cancelJob: vi.fn(), removeJob: vi.fn() }),
}));

import { agruparFila, mesclarFila } from '@/shared/filaGlobal/useWorkbenchQueue';
import { GavetaDaFila } from '../GavetaDaFila';

const FILA_PAUSADA = 'Fila pausada: começa quando você retomar';
const SEM_VAGA = 'Aguardando vez na fila de render';

/** O job otimista do clique em "Renderizar" (`registerJob`), antes de o backend responder. */
const DO_CLIQUE: QueueJob = {
  id: 'render:c7',
  tipo: 'render',
  familia: 'midia',
  corteId: 'c7',
  projetoId: 'p1',
  alvo: 'LIVE 265 · corte 7',
  rotuloTipo: 'render',
  rotulo: 'LIVE 265 · corte 7',
  estado: 'rodando',
  progresso: 0,
  etapa: 'Iniciando render final',
  erro: '',
  terminalDesde: null,
  iniciadoEm: 1,
  atualizadoEm: 1,
  historico: [{ em: 1, estado: 'rodando', etapa: 'Iniciando render final', progresso: 0 }],
  ausenteDesde: null,
};

/** O job `render:<corte>` como o `/export/fila-global` o publica. */
function doBackend(estado: JobEstado, etapa: string) {
  return {
    id: 'render:c7',
    tipo: 'render',
    familia: 'midia' as const,
    rotulo_tipo: 'render',
    corte_id: 'c7',
    projeto_id: 'p1',
    corte_numero: 7,
    projeto_titulo: 'LIVE 265',
    estado,
    progresso: 1,
    etapa,
    erro: '',
    thumbnail_path: null,
  };
}

function gavetaDepoisDoPoll(estado: JobEstado, etapa: string) {
  const fila: EstadoFila = mesclarFila({ jobs: [DO_CLIQUE], dispensados: [] }, [doBackend(estado, etapa)], 2);
  h.jobs = fila.jobs;
  h.grupos = agruparFila(fila.jobs);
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

describe('o render que espera a vez fica em Esperando (§7.11)', () => {
  it.each([
    ['segurado pela fila pausada', FILA_PAUSADA],
    ['sem vaga livre', SEM_VAGA],
  ])('%s: sai de Agora e vai para Esperando', (_caso, etapa) => {
    const html = gavetaDepoisDoPoll('aguardando', etapa);

    expect(secao(html, 'Agora')).toBe('');
    const esperando = secao(html, 'Esperando');
    expect(esperando).toContain('265 · corte 7');
    expect(esperando).toContain(etapa);
  });

  it('o selo é o da espera: a posição na fila, não "rodando"', () => {
    const esperando = secao(gavetaDepoisDoPoll('aguardando', FILA_PAUSADA), 'Esperando');

    expect(esperando).toContain('title="Posição na fila"');
    expect(esperando).toContain('>1º<');
    expect(esperando).not.toContain('>rodando<');
  });

  it('o resumo do cabeçalho conta o render como esperando', () => {
    const html = gavetaDepoisDoPoll('aguardando', FILA_PAUSADA);

    expect(html).toContain('>1 esperando<');
  });

  it('ao pegar a vaga, o render volta para Agora', () => {
    const html = gavetaDepoisDoPoll('rodando', 'Iniciando render final');

    expect(secao(html, 'Esperando')).toBe('');
    expect(secao(html, 'Agora')).toContain('265 · corte 7');
  });
});
