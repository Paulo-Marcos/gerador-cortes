import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { PendenciaDePublicacao, PendenciasDaFila } from '@/features/shorts/loteApi';
import { PENDENCIAS_KEY } from '@/features/shorts/usePendencias';
import { SEM_BACKEND } from '@/shared/qualidade/__tests__/estadoDeErroNaTela';

// D-1336 · RN-54 na tela cheia: a rota `/fila` mostra a mesma lista da gaveta. O hook e o
// componente são os de verdade; a resposta do backend entra pelo cache do TanStack Query.

const h = vi.hoisted(() => ({ fila: {} as Record<string, unknown> }));

vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));
vi.mock('@/shared/filaGlobal/useWorkbenchQueue', () => ({ useWorkbenchQueue: () => h.fila }));

import FilaComPendencias from '../FilaComPendencias';

const AVISO_DAS_PENDENCIAS = 'Não consegui consultar as publicações pendentes';

const pendencia = (id: string, extra: Partial<PendenciaDePublicacao> = {}): PendenciaDePublicacao => ({
  id,
  lote_id: 'antigo',
  alvo_tipo: 'short',
  alvo_id: `alvo-${id}`,
  plataforma: 'tiktok',
  plataforma_rotulo: 'TikTok',
  rotulo: `Vídeo ${id}`,
  estado: 'sua_vez',
  detalhe: 'a aba está pronta',
  agendado_para: '',
  idade_dias: 3,
  retomada: false,
  situacao: 'viva',
  ...extra,
});

const job = {
  id: 'render:1', tipo: 'render', familia: 'midia', corteId: 'c1', projetoId: 'p1',
  alvo: '265', rotuloTipo: 'render', rotulo: 'corte 7 → render', estado: 'rodando',
  progresso: 42, etapa: 'compondo', erro: '', terminalDesde: null,
  iniciadoEm: 0, atualizadoEm: 0, historico: [], ausenteDesde: null,
};

/** A chave que o hook monta sem lote: `''` de id e `true` de terminado. */
const CHAVE = [...PENDENCIAS_KEY, '', true];
const lista = (extra: Partial<PendenciasDaFila> = {}): PendenciasDaFila => ({
  prazo_dias: 14,
  vivas: [],
  fora: [],
  ...extra,
});

const novoCliente = () => new QueryClient({ defaultOptions: { queries: { retry: false, retryOnMount: false } } });

const respondido = (resposta: PendenciasDaFila) => {
  const cliente = novoCliente();
  cliente.setQueryData(CHAVE, resposta);
  return cliente;
};

async function quebrado() {
  const cliente = novoCliente();
  await cliente.prefetchQuery({ queryKey: CHAVE, queryFn: () => Promise.reject(new Error('fora')) });
  return cliente;
}

const montar = (cliente: QueryClient) =>
  renderToStaticMarkup(
    <QueryClientProvider client={cliente}>
      <FilaComPendencias />
    </QueryClientProvider>,
  );

const quantosAlertas = (html: string) => html.split('role="alert"').length - 1;

beforeEach(() => {
  h.fila = {
    jobs: [],
    removeJob: vi.fn(),
    cancelJob: vi.fn(),
    clearAll: vi.fn(),
    falha: null,
    carregando: false,
    tentarDeNovo: vi.fn(),
  };
});

describe('D-1336 · pendências na tela cheia da Fila', () => {
  it('com pendência e sem job, mostra a lista e não diz que não há nada', () => {
    const html = montar(respondido(lista({ vivas: [pendencia('a')] })));
    expect(html).toContain('aria-label="Para publicar"');
    expect(html).toContain('Vídeo a');
    expect(html).toContain('aria-label="Dispensar: Vídeo a (TikTok)"');
    expect(html).not.toContain('Nada na fila');
  });

  it('só com pendência fora da fila, também não diz que não há nada', () => {
    const html = montar(respondido(lista({ fora: [pendencia('b', { situacao: 'vencida' })] })));
    expect(html).toContain('aria-label="Fora da fila"');
    expect(html).not.toContain('Nada na fila');
  });

  it('com job e pendência, mostra as duas', () => {
    h.fila.jobs = [job];
    const html = montar(respondido(lista({ vivas: [pendencia('a')] })));
    expect(html).toContain('Vídeo a');
    expect(html).toContain('aria-label="Jobs da fila"');
  });

  it('sem pendência nem job, diz que não há nada', () => {
    const html = montar(respondido(lista()));
    expect(html).toContain('Nada na fila');
    expect(html).not.toContain('aria-label="Para publicar"');
  });

  it('antes da resposta das pendências é carregando, não vazio', () => {
    const html = montar(novoCliente());
    expect(html).toContain('data-estado="carregando"');
    expect(html).not.toContain('Nada na fila');
  });

  it('falha nas pendências avisa e não diz que não há nada', async () => {
    const html = montar(await quebrado());
    expect(html).toContain(AVISO_DAS_PENDENCIAS);
    expect(html).not.toContain('Nada na fila');
  });

  it('com a fila fora, um aviso só', async () => {
    h.fila.falha = SEM_BACKEND;
    const html = montar(await quebrado());
    expect(html).toContain('Não consegui consultar a fila');
    expect(html).not.toContain(AVISO_DAS_PENDENCIAS);
    expect(quantosAlertas(html)).toBe(1);
  });
});
