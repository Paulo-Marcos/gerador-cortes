import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import type { Corte } from '@/types/models';

// D-1162: o modal também abre do menu ⋯ do editor, onde a lista de cortes saiu
// (D-1150). O subtítulo fala da tela, que existe atrás em qualquer lugar.

// Sem DOM, o portal vira o próprio conteúdo e o `document` é um esqueleto.
vi.mock('react-dom', async (original) => ({
  ...(await original<typeof import('react-dom')>()),
  createPortal: (filho: unknown) => filho,
}));
vi.mock('../MetadataCard', () => ({ MetadataCard: () => null }));
vi.stubGlobal('document', { querySelector: () => null, body: {} });

const { MetadadosDoCorteModal } = await import('../MetadadosDoCorteModal');

const status = statusExportPendente({ corte_id: 'c1', numero: 1, titulo: 'Um corte' });

function desenhar(corte?: Corte) {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>
          <MetadadosDoCorteModal projetoId="p1" status={status} corte={corte} aoFechar={() => {}} />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe('o subtítulo do modal de metadados do corte', () => {
  it('editando: fala da tela atrás, e não de uma lista', () => {
    const html = desenhar({ id: 'c1', numero: 1 } as unknown as Corte);
    expect(html).toContain('metadados do corte — edite aqui; a tela atrás fica onde estava');
    expect(html).not.toContain('lista atrás');
  });

  it('só consultando: o mesmo', () => {
    const html = desenhar();
    expect(html).toContain('metadados do corte — só consulta; a tela atrás fica onde estava');
    expect(html).not.toContain('lista atrás');
  });
});
