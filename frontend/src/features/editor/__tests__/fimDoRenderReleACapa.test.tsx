import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { metadataKey } from '@/shared/chavesDeCache';
import { pipelineStatusKey, useRenderFinal } from '../useRender';
import { assentar, montar } from './domMinimo';

// RN-76: é o vídeo novo que deixa a capa do TikTok falando de um quadro que saiu dele.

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

it('o fim do render relê o metadado do corte', async () => {
  const qc = new QueryClient();
  qc.setQueryData(metadataKey('c1'), {});
  h.obterStatus.mockResolvedValue({ state: 'running', running: true, fases: {} });
  limpar = montar(<QueryClientProvider client={qc}><Sonda /></QueryClientProvider>, {}).limpar;
  await assentar();
  render.iniciar({ startFrom: 'grade' });
  await assentar();
  expect(qc.getQueryState(metadataKey('c1'))?.isInvalidated).toBe(false);

  h.obterStatus.mockResolvedValue({ state: 'done', running: false, fases: {} });
  await qc.invalidateQueries({ queryKey: pipelineStatusKey('c1') });
  await assentar();
  expect(qc.getQueryState(metadataKey('c1'))?.isInvalidated).toBe(true);
});
