import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import type { ControleDaFila } from '@/features/channels/api/escalonamento';
import { RitmoDaFilaForm } from '@/features/channels/RitmoDaFilaForm';
import type { StatusExportCorte } from '@/types/models';
import { FILAS_KEY } from '../FrasesDaFila';
import { agendaKey } from '../useAgendaDoLote';

/** RN-84: onde o operador agenda, a tela diz como está a fila, e só o que é verdade. */
vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  globalThis.fetch = (() => new Promise<Response>(() => {})) as typeof fetch;
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));

const { PublicarEmLoteModal } = await import('../PublicarEmLoteModal');
const { PublicarTiktokModal } = await import('@/features/projeto-detalhe/PublicarTiktokModal');

const FRASE = '36 na fila, até qua 16/01. Fila grande: até 5 por dia.';
const fila = (plataforma: string) => ({ plataforma, grande: true, frase: FRASE });

function desenhar(tela: ReactElement, semear: (cliente: QueryClient) => void = () => {}) {
  const cliente = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  semear(cliente);
  return renderToStaticMarkup(
    <QueryClientProvider client={cliente}>
      <ToastProvider>
        <TooltipProvider>
          <MemoryRouter>{tela}</MemoryRouter>
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe('a fila onde se agenda', () => {
  it('o lote de shorts mostra a frase que veio com a agenda', () => {
    const short = { id: 's1', numero: 1, titulo: 'Um', status: 'renderizado', arquivo_short_path: 'a.mp4', duracao_seg: 30 };
    const html = desenhar(
      <PublicarEmLoteModal
        open
        onClose={() => {}}
        shorts={[short] as never}
        publicacoes={[]}
        selecaoInicial={['s1']}
        plataformasIniciais={['tiktok']}
      />,
      (cliente) =>
        cliente.setQueryData(agendaKey(['short:s1'], ['tiktok']), { itens: [], filas: [fila('tiktok')] }),
    );

    expect(html).toContain(FRASE);
  });

  it('o avulso do TikTok horizontal mostra a frase e diz o que ela não conta', () => {
    const corte = { corte_id: 'c1', numero: 1, titulo: 'Corte 1' } as StatusExportCorte;
    const html = desenhar(
      <PublicarTiktokModal open onClose={() => {}} projetoId="p1" cortes={[corte]} />,
      (cliente) =>
        cliente.setQueryData([...FILAS_KEY, ['tiktok_horizontal'], 1], { filas: [fila('tiktok_horizontal')] }),
    );

    expect(html).toContain(FRASE);
    expect(html).toContain('A fila conta os lotes; os avulsos daqui ainda não.');
  });
});

describe('o controle desligado', () => {
  const ligado: ControleDaFila = { ligado: true, meta_dias: 5, maximo_por_dia: 5, intervalo_extra_min: 60 };
  const formulario = (controle: ControleDaFila) =>
    desenhar(<RitmoDaFilaForm destino="tiktok" rotulo="TikTok" fila={controle} padrao={ligado} />);

  it('não promete vídeos a mais por dia', () => {
    expect(formulario(ligado)).toContain('Os vídeos a mais entram nos próximos dias');

    const html = formulario({ ...ligado, ligado: false });
    expect(html).not.toContain('Os vídeos a mais entram');
    expect(html).toContain('a fila segue só os blocos acima');
  });
});
