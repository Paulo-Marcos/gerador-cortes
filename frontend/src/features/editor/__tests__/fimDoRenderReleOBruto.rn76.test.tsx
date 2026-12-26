import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { statusBrutoKey } from '@/shared/chavesDeCache';
import { pipelineStatusKey, useRenderFinal } from '../useRender';
import { assentar, montar } from './domMinimo';

// RN-76: o aviso de "vídeo final antigo" vem no status do bruto. Sem reler no fim do
// render, a barra seguia acusando o vídeo que acabou de ser refeito.

const h = vi.hoisted(() => ({ obterStatus: vi.fn() }));
vi.mock('../api/render', () => ({
  renderApi: { obterPipelineStatus: h.obterStatus, renderizarRemotion: vi.fn().mockResolvedValue({}) },
}));

let render: ReturnType<typeof useRenderFinal>;
function Sonda() {
  render = useRenderFinal('c1', { aoMudarStatus: vi.fn() });
  return null;
}
let limpar: () => Promise<void> = async () => undefined;
afterEach(() => limpar());

it('o fim do render relê o status do bruto', async () => {
  const qc = new QueryClient();
  qc.setQueryData(statusBrutoKey('c1'), { final_defasado: true });
  h.obterStatus.mockResolvedValue({ state: 'running', running: true, fases: {} });
  limpar = montar(<QueryClientProvider client={qc}><Sonda /></QueryClientProvider>, {}).limpar;
  await assentar();
  render.iniciar({ startFrom: 'grade' });
  await assentar();
  // Começar o render também relê; daqui em diante, só o fim conta.
  qc.setQueryData(statusBrutoKey('c1'), { final_defasado: true });
  expect(qc.getQueryState(statusBrutoKey('c1'))?.isInvalidated).toBe(false);

  h.obterStatus.mockResolvedValue({ state: 'done', running: false, fases: {} });
  await qc.invalidateQueries({ queryKey: pipelineStatusKey('c1') });
  await assentar();
  expect(qc.getQueryState(statusBrutoKey('c1'))?.isInvalidated).toBe(true);
});
