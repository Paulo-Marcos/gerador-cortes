import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import { useCapaDaLinha } from '@/features/projeto-detalhe/useCapaDaLinha';
import { exportStatusKey } from '@/shared/chavesDeCache';
import { CapaTikTokSlot } from '../CapaTikTokSlot';
import { metadataKey } from '../useMetadataCard';

// D-1211: o react-query (5.104, useBaseQuery) escreve "No queryFn was passed" no
// console a CADA render de um `useQuery` sem `queryFn` — `enabled: false` não o
// poupa. Duas leituras só queriam a hora do dado em cache e caíam nisso.

const errosDoConsole = () => {
  const espiao = vi.spyOn(console, 'error').mockImplementation(() => undefined);
  return () => espiao.mock.calls.map((args) => String(args[0]));
};

afterEach(() => vi.restoreAllMocks());

const montar = (qc: QueryClient, filho: React.ReactNode) =>
  renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <TooltipProvider>
          <MemoryRouter>{filho}</MemoryRouter>
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );

function MiniaturaDaLinha() {
  return <img src={useCapaDaLinha('p1', 'thumbnails/thumb_c1.png') ?? ''} alt="" />;
}

describe('console limpo nas capas versionadas (D-1211)', () => {
  it('a capa do TikTok lê a hora do metadado sem o erro de queryFn', () => {
    const qc = new QueryClient();
    qc.setQueryData(metadataKey('c1'), { id: 'm1', corte_id: 'c1' }, { updatedAt: 1_000 });
    const erros = errosDoConsole();

    const html = montar(
      qc,
      <CapaTikTokSlot
        projetoId="p1"
        corteId="c1"
        capaPath="thumbnails/capa_tiktok_c1.png"
        onAtualizou={() => undefined}
      />,
    );

    expect(html).toContain('capa_tiktok_c1.png?v=1000');
    expect(erros().filter((e) => e.includes('No queryFn was passed'))).toEqual([]);
  });

  it('a miniatura da linha lê a hora do status de export sem o erro de queryFn', () => {
    const qc = new QueryClient();
    qc.setQueryData(exportStatusKey('p1'), { cortes: [] }, { updatedAt: 2_000 });
    const erros = errosDoConsole();

    const html = montar(qc, <MiniaturaDaLinha />);

    expect(html).toContain('thumb_c1.png?v=2000');
    expect(erros().filter((e) => e.includes('No queryFn was passed'))).toEqual([]);
  });
});
