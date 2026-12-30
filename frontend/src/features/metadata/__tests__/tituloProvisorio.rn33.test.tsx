import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import type { Corte, MetadadoCorte } from '@/types/models';

// RN-33: o Fire ligado antes de gerar copia o "Corte manual #N" para o título. A tela tem de
// dizer que aquilo não é título, e oferecer a geração ali, sem reescrever o que já existe.

const h = vi.hoisted(() => ({ gerar: vi.fn(async () => ({})), regerar: vi.fn(async () => ({})) }));

vi.mock('@/features/ia', async (original) => ({
  ...(await original<typeof import('@/features/ia')>()),
  geracaoIaApi: { gerarMetadadosClaude: h.gerar, regerarMetadadosClaude: h.regerar },
}));

const { MetadataCard } = await import('../MetadataCard');
const { metadataKey } = await import('../useMetadataCard');
const { pedirGeracao } = await import('../geracaoDoCard');

const FALTA = 'Gere os metadados antes de gerar a capa.';
const provisorio = {
  titulo_youtube: '🔥 Corte manual #3',
  titulo_provisorio: true,
  impedimento_da_capa: FALTA,
  descricao_youtube: 'Descrição que o operador escreveu',
  texto_capa: '',
};
const comTitulo = { ...provisorio, titulo_youtube: '🔥 A conta dos juros', titulo_provisorio: false, impedimento_da_capa: '' };

function renderizar(meta: Partial<MetadadoCorte>) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  qc.setQueryData(metadataKey('c1'), { id: 'm1', corte_id: 'c1', is_fire: true, tags_youtube: [], ...meta } as MetadadoCorte);
  const corte = { id: 'c1', projeto_id: 'p1', numero: 3, titulo_proposto: 'Corte manual #3', desvios: [] } as unknown as Corte;
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <TooltipProvider>
          <MemoryRouter>
            <MetadataCard projetoId="p1" cut={corte} variant="modal" />
          </MemoryRouter>
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  h.gerar.mockClear();
  h.regerar.mockClear();
});

describe('corte só com o nome provisório', () => {
  it('avisa no título e põe a geração no lugar do prompt da capa', () => {
    const html = renderizar(provisorio);

    expect(html).toContain('só o nome provisório');
    expect(html).toContain(FALTA);
    expect(html).toContain('aria-label="Gerar metadados com o Claude"');
    expect(html).not.toContain('prompt da capa com o Claude');
  });

  it('com título de verdade, a capa volta e o aviso some', () => {
    const html = renderizar(comTitulo);

    expect(html).not.toContain('só o nome provisório');
    expect(html).toContain('Gerar prompt da capa com o Claude');
  });

  it('gerar preenche só o que falta: a descrição do operador não é reescrita', async () => {
    await pedirGeracao('c1', provisorio, 'claude');

    expect(h.gerar).toHaveBeenCalledWith('c1', 'claude');
    expect(h.regerar).not.toHaveBeenCalled();
  });
});
