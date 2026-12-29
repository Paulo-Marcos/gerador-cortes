import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { expect, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import type { Corte, MetadadoCorte } from '@/types/models';
import { MetadataCard } from '../MetadataCard';
import { metadataKey } from '../useMetadataCard';

// RN-76: o modal diz que o quadro da capa saiu do vídeo, ao lado dos botões que a trocam.

const corte = { id: 'c1', projeto_id: 'p1', numero: 1, titulo_proposto: 'Corte 1' } as unknown as Corte;

function modal(capa_tiktok_fora_do_video?: boolean) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  qc.setQueryData(metadataKey('c1'), {
    id: 'm1', corte_id: 'c1', is_fire: false, titulo_youtube: 'T', descricao_youtube: '',
    tags_youtube: [], opcoes_titulo: [], opcoes_texto_capa: [], texto_capa: 'CAPA',
    prompt_thumbnail: 'p', thumbnail_path: '',
    thumbnail_tiktok_path: 'thumbnails/capa_tiktok_c1.png', capa_tiktok_fora_do_video,
  } as MetadadoCorte);
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <ToastProvider><TooltipProvider><MemoryRouter>
        <MetadataCard projetoId="p1" cut={corte} variant="tela" />
      </MemoryRouter></TooltipProvider></ToastProvider>
    </QueryClientProvider>,
  );
}

it.each([[true, true], [false, false], [undefined, false]])('quadro fora do vídeo = %s: avisa = %s', (fora, avisa) => {
  expect(modal(fora).includes('A capa do TikTok é um quadro que não está mais no vídeo.')).toBe(avisa);
});
