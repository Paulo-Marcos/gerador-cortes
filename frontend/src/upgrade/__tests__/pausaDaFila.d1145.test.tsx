import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { LOTE_KEY } from '@/features/shorts/useLotePublicacao';
import type { JobEstado, QueueJob } from '@/shared/filaGlobal/useWorkbenchQueue';

// D-1145 (DIRECAO §7.11): "Pausar a fila", secundária, no pé da gaveta. Pausada, o botão vira
// "Retomar a fila" e o resumo do cabeçalho diz que a fila está pausada. O estado vem do backend
// (GET /fila-de-render/pausa), e é por isso que ele sobrevive a recarregar a página.

const h = vi.hoisted(() => ({
  jobs: [] as unknown[],
  grupos: [] as unknown[],
  api: { pausar: vi.fn(), retomar: vi.fn() },
}));

vi.mock('@/shared/filaGlobal/useWorkbenchQueue', async (importarOriginal) => ({
  ...(await importarOriginal<typeof import('@/shared/filaGlobal/useWorkbenchQueue')>()),
  useWorkbenchQueue: () => ({ jobs: h.jobs, grupos: h.grupos, cancelJob: vi.fn(), removeJob: vi.fn() }),
}));

vi.mock('@/shared/filaGlobal/api', async (importarOriginal) => {
  const original = await importarOriginal<typeof import('@/shared/filaGlobal/api')>();
  return {
    filaGlobalApi: {
      ...original.filaGlobalApi,
      pausarFila: () => h.api.pausar(),
      retomarFila: () => h.api.retomar(),
    },
  };
});

import { agruparFila } from '@/shared/filaGlobal/useWorkbenchQueue';
import { PAUSA_KEY, mudarPausa } from '@/shared/filaGlobal/usePausaDaFila';
import { resumoDaFila } from '../cartaoDaFila';
import { GavetaDaFila } from '../GavetaDaFila';

function job(id: string, estado: JobEstado): QueueJob {
  return {
    id,
    tipo: 'render',
    familia: 'midia',
    corteId: id,
    projetoId: '265',
    alvo: `265 · corte ${id}`,
    rotuloTipo: 'render',
    rotulo: `265 · corte ${id} → render`,
    estado,
    progresso: 30,
    etapa: '',
    erro: '',
    terminalDesde: null,
    iniciadoEm: 1,
    atualizadoEm: 1,
    historico: [],
    ausenteDesde: null,
  };
}

const JOBS = [job('1', 'rodando'), job('2', 'aguardando')];

function desenhar(pausa: { pausada: boolean } | undefined) {
  h.jobs = JOBS;
  h.grupos = agruparFila(JOBS);
  const cliente = new QueryClient();
  cliente.setQueryData(LOTE_KEY, { lote: null });
  if (pausa) cliente.setQueryData(PAUSA_KEY, pausa);
  return renderToStaticMarkup(
    <QueryClientProvider client={cliente}>
      <GavetaDaFila aberta aoFechar={() => {}} aoAbrirTelaCheia={() => {}} />
    </QueryClientProvider>,
  );
}

const botao = (html: string, texto: string) =>
  html.match(new RegExp(`<button[^>]*>(?:(?!</button>).)*${texto}(?:(?!</button>).)*</button>`, 's'))?.[0] ?? '';

beforeEach(() => {
  h.api.pausar.mockReset();
  h.api.retomar.mockReset();
});

describe('o pé da gaveta (§7.11)', () => {
  it('com a fila andando, oferece "Pausar a fila" como secundária', () => {
    const html = desenhar({ pausada: false });
    const pausar = botao(html, 'Pausar a fila');
    expect(pausar).toContain('data-variant="secundario"');
    expect(pausar).not.toContain('disabled=""');
    expect(html).toContain('Os renders seguem com a gaveta fechada.');
    expect(html).not.toContain('data-variant="primario"');
  });

  it('pausada, o botão vira "Retomar a fila" e o pé explica o que a pausa faz', () => {
    const html = desenhar({ pausada: true });
    expect(botao(html, 'Retomar a fila')).toContain('data-variant="secundario"');
    expect(html).not.toContain('Pausar a fila');
    expect(html).toContain('Fila pausada: o render em curso termina e o próximo espera.');
  });

  it('pausada, o resumo do cabeçalho começa dizendo isso', () => {
    expect(desenhar({ pausada: true })).toMatch(/<p[^>]*>fila pausada · 1 em curso · 1 esperando<\/p>/);
    expect(desenhar({ pausada: false })).toMatch(/<p[^>]*>1 em curso · 1 esperando<\/p>/);
  });

  it('antes de o backend responder, o botão não chuta um estado: fica desligado', () => {
    expect(botao(desenhar(undefined), 'Pausar a fila')).toContain('disabled=""');
  });
});

describe('o resumo pausado (cartaoDaFila)', () => {
  it('a pausa vem na frente, e a fila vazia também diz que está pausada', () => {
    expect(resumoDaFila(agruparFila(JOBS), false, true)).toBe('fila pausada · 1 em curso · 1 esperando');
    expect(resumoDaFila([], false, true)).toBe('fila pausada · nada na fila');
    expect(resumoDaFila([], true)).toBe('lote de publicação');
  });
});

describe('mudar a pausa fala com o backend', () => {
  it('pausar chama /pausar e devolve o estado que o backend confirmou', async () => {
    h.api.pausar.mockResolvedValue({ pausada: true });
    await expect(mudarPausa(true)).resolves.toEqual({ pausada: true });
    expect(h.api.pausar).toHaveBeenCalledTimes(1);
    expect(h.api.retomar).not.toHaveBeenCalled();
  });

  it('retomar chama /retomar', async () => {
    h.api.retomar.mockResolvedValue({ pausada: false });
    await expect(mudarPausa(false)).resolves.toEqual({ pausada: false });
    expect(h.api.retomar).toHaveBeenCalledTimes(1);
    expect(h.api.pausar).not.toHaveBeenCalled();
  });
});
