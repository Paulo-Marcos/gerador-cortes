import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import type { Corte } from '@/types/models';

// RN-76: bruto regerado depois do render: a barra das três telas diz que o vídeo final é antigo.

const h = vi.hoisted(() => ({ statusBruto: {} as { final_defasado?: boolean } }));

vi.mock('../useBruto', () => ({ useStatusBruto: () => ({ data: h.statusBruto }) }));
vi.mock('../useCortes', () => ({ useCorte: () => ({ dataUpdatedAt: 1 }) }));

const { PendenciasDoCorte } = await import('../PendenciasDoCorte');

const desenhar = (final_defasado: boolean) => {
  h.statusBruto = { final_defasado };
  const corte = { id: 'c1', alertas_conferir: [], cenas_remotion: [], youtube_video_id: '' } as unknown as Corte;
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <PendenciasDoCorte corte={corte} />
    </QueryClientProvider>,
  );
};

describe('pendência do vídeo final antigo', () => {
  it('aparece quando o vídeo saiu de outro bruto', () => {
    expect(desenhar(true)).toContain('vídeo final de bruto antigo');
  });

  it('some quando o vídeo é o do bruto atual', () => {
    expect(desenhar(false)).toBe('');
  });
});
