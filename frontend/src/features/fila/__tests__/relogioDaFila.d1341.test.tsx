import type { ReactNode } from 'react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { assentar } from '@/features/editor/__tests__/domMinimo';
import { abrirTela, elementos, textoDe, type Props } from '@/features/editor/__tests__/telaSemDom';

// D-1341: o tempo do job andava de carona nos renders sem novidade da fila. Eles acabaram, e o
// tempo precisa de relógio próprio: é no job parado que o operador olha se está andando.

const h = vi.hoisted(() => ({ jobs: [] as unknown[] }));
vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));
vi.mock('@/shared/filaGlobal/useWorkbenchQueue', () => ({
  useWorkbenchQueue: () => ({ jobs: h.jobs, removeJob: vi.fn(), cancelJob: vi.fn(), clearAll: vi.fn() }),
}));

import FilaPage from '../FilaPage';

const INICIO = Date.parse('2026-12-24T12:00:00Z');
const job = (extra: object) => ({
  id: 'render:1',
  familia: 'midia',
  rotulo: 'corte 7 → render',
  estado: 'rodando',
  progresso: 50,
  etapa: 'compondo',
  erro: '',
  terminalDesde: null,
  iniciadoEm: INICIO,
  atualizadoEm: INICIO,
  ...extra,
});

type Tela = Awaited<ReturnType<typeof abrirTela>>;
let abertas: Tela[] = [];

beforeEach(() => {
  // Só o relógio: o React e as promessas seguem no tempo de verdade.
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'], now: INICIO + 5_000 });
});
afterEach(async () => {
  for (const tela of abertas.reverse()) await tela.limpar();
  abertas = [];
  vi.useRealTimers();
});

/** Desce da página até o tempo da linha, montando cada componente de verdade. */
async function abrirTempo(): Promise<Tela> {
  let tela = await abrirTela('/', () => FilaPage({}));
  for (const nome of ['LinhaJob', 'TempoDoJob']) {
    const filho = elementos(tela.arvore()).find((e) => (e.type as { name?: string }).name === nome)!;
    const Componente = filho.type as (props: Props) => ReactNode;
    await tela.limpar();
    tela = await abrirTela('/', () => Componente(filho.props));
  }
  abertas.push(tela);
  return tela;
}
const texto = (tela: Tela) => elementos(tela.arvore()).map(textoDe).join('');

async function passar(ms: number) {
  vi.advanceTimersByTime(ms);
  await assentar();
}

it('o tempo do job que roda anda sozinho, sem novidade na fila', async () => {
  h.jobs = [job({})];
  const tela = await abrirTempo();
  expect(texto(tela)).toBe('5 s');
  await passar(4_000);
  expect(texto(tela)).toBe('9 s');
});

it('o job que acabou de entrar ganha o tempo sem esperar novidade', async () => {
  h.jobs = [job({ iniciadoEm: INICIO + 5_000 })];
  const tela = await abrirTempo();
  expect(texto(tela)).toBe('');
  await passar(2_000);
  expect(texto(tela)).toBe('2 s');
});

it('o tempo do job que terminou fica parado, sem relógio ligado', async () => {
  h.jobs = [job({ estado: 'concluido', terminalDesde: INICIO + 3_000 })];
  const tela = await abrirTempo();
  await passar(4_000);
  expect(texto(tela)).toBe('3 s');
  expect(vi.getTimerCount()).toBe(0);
});
