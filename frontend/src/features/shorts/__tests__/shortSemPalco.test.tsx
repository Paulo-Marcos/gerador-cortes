import { renderToStaticMarkup } from 'react-dom/server';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';

// D-1347: o gerador do palco falhou, e o short saiu sem o fundo e a moldura do canal.
// A tela diz isso e o que fazer em todo lugar de onde ele pode ir ao ar.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  globalThis.fetch = (() => new Promise<Response>(() => {})) as typeof fetch;
  return { prontos: [] as unknown[] };
});
vi.mock('../useShortsProntos', async (original) => ({
  ...(await original<typeof import('../useShortsProntos')>()),
  useShortsProntos: () => ({ data: { shorts: h.prontos }, isLoading: false, isError: false }),
}));
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));

const { CandidatoCard } = await import('../CandidatoCard');
const { default: ShortsProntosPage } = await import('../ShortsProntosPage');
const { PublicarEmLoteModal } = await import('../PublicarEmLoteModal');
const { paraOLote } = await import('../centralProntos');

const VIDEO = 'Este vídeo saiu sem o palco do canal.';
const PREVIA = 'Esta prévia saiu sem o palco do canal.';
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
  aviso_do_trecho: null,
  saiu_sem_palco: null,
  ...campos,
});
const daCentral = {
  corte_numero: 1,
  corte_titulo: 'c',
  projeto_id: 'p1',
  projeto_titulo: 'l',
  publicadas: [],
  pendentes: ['tiktok'],
  post: { gerado: false },
  capa: { tem_capa: false },
  atualizado_em: '',
};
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
const vezes = (texto: string, frase: string) => texto.split(frase).length - 1;

let tela: Tela | undefined;
afterEach(async () => {
  await tela?.limpar();
});

describe('o short que saiu sem o palco', () => {
  it('no cartão do renderizado, avisa uma vez e manda renderizar de novo', () => {
    const html = cartao({ saiu_sem_palco: 'video' });
    expect(vezes(html, VIDEO)).toBe(1);
    expect(html).toContain('Renderize de novo antes de publicar.');
  });

  it('no candidato com prévia, avisa que foi a prévia', () => {
    const html = cartao({ status: 'aprovado', arquivo_short_path: '', arquivo_previa_path: 'p.mp4', saiu_sem_palco: 'previa' });
    expect(vezes(html, PREVIA)).toBe(1);
    expect(html).not.toContain(VIDEO);
  });

  it('cala quando o palco saiu ou foi desligado de propósito', () => {
    expect(cartao({})).not.toContain('sem o palco do canal');
    expect(cartao({ moldura: 'nenhuma', status: 'aprovado' })).not.toContain('sem o palco do canal');
  });

  it('na central de prontos, avisa só no short que saiu sem', () => {
    h.prontos = [short({ saiu_sem_palco: 'video', ...daCentral }), short({ id: 's2', ...daCentral })];
    expect(vezes(comProvedores(<ShortsProntosPage />), VIDEO)).toBe(1);
  });

  it('no lote, avisa na linha do short', async () => {
    const shorts = paraOLote([
      short({ saiu_sem_palco: 'video', ...daCentral }),
      short({ id: 's2', ...daCentral }),
    ] as unknown as Parameters<typeof paraOLote>[0]);
    tela = await montarDialogo(
      <PublicarEmLoteModal open onClose={vi.fn()} shorts={shorts} plataformasIniciais={['youtube_shorts']} />,
      clienteSemRede(() => undefined),
    );
    expect(vezes(tela.texto(), VIDEO)).toBe(1);
  });
});
