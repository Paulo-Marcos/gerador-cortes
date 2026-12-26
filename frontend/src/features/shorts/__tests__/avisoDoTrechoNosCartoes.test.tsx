import { renderToStaticMarkup } from 'react-dom/server';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';

// RN-73: o aviso do trecho chega ao cartão do candidato, uma vez só, e à central de prontos.

const h = vi.hoisted(() => ({ prontos: [] as unknown[] }));
vi.mock('../useShortsProntos', async (original) => ({
  ...(await original<typeof import('../useShortsProntos')>()),
  useShortsProntos: () => ({ data: { shorts: h.prontos }, isLoading: false, isError: false }),
}));

const { CandidatoCard } = await import('../CandidatoCard');
const { default: ShortsProntosPage } = await import('../ShortsProntosPage');

const VIDEO = 'Este vídeo ainda mostra um trecho que saiu do corte.';
const FORA = 'O trecho deste short saiu do corte.';
const short = (campos: object) => ({
  id: 's1',
  numero: 1,
  titulo: 'Trecho um',
  status: 'renderizado',
  arquivo_short_path: 'a.mp4',
  arquivo_previa_path: '',
  inicio_seg: 0,
  fim_seg: 30,
  duracao_seg: 30,
  score: 8,
  origem: 'ia',
  segmentos: [],
  ...campos,
});
const comProvedores = (tela: ReactNode) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } })}>
      <ToastProvider>
        <TooltipProvider>
          <MemoryRouter>{tela}</MemoryRouter>
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
const cartao = (campos: object) => {
  const props = { short: short(campos), corteId: 'c1', emFoco: true, ocupado: false, aberto: false };
  return comProvedores(<CandidatoCard {...(props as unknown as Parameters<typeof CandidatoCard>[0])} />);
};
const vezes = (html: string, frase: string) => html.split(frase).length - 1;

describe('o aviso do trecho nos cartões', () => {
  it('no candidato sem vídeo, diz que o trecho saiu do corte', () => {
    const aviso_do_trecho = { fora_do_corte: true, video_tem_removido: false, sem_registro: false };
    expect(vezes(cartao({ status: 'aprovado', arquivo_short_path: '', aviso_do_trecho }), FORA)).toBe(1);
    expect(vezes(cartao({ status: 'aprovado', aviso_do_trecho: null }), FORA)).toBe(0);
  });

  it('no renderizado, aparece uma vez, no painel de publicação', () => {
    const aviso_do_trecho = { fora_do_corte: false, video_tem_removido: true, sem_registro: false };
    expect(vezes(cartao({ aviso_do_trecho }), VIDEO)).toBe(1);
  });

  it('na central de prontos, aparece no cartão do short', () => {
    const aviso_do_trecho = { fora_do_corte: false, video_tem_removido: true, sem_registro: false };
    const daCentral = { corte_numero: 1, corte_titulo: 'c', projeto_id: 'p1', projeto_titulo: 'l', publicadas: [], pendentes: ['tiktok'], post: { gerado: false }, capa: { tem_capa: false }, atualizado_em: '' };
    h.prontos = [short({ aviso_do_trecho, ...daCentral }), short({ id: 's2', aviso_do_trecho: null, ...daCentral })];
    expect(vezes(comProvedores(<ShortsProntosPage />), VIDEO)).toBe(1);
  });
});
