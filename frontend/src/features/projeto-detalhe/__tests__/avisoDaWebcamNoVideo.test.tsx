import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import type { Corte } from '@/types/models';
import { AvisoDaWebcamNoVideo } from '../AvisoDaWebcamNoVideo';

// RN-56 e RN-69: em Cortes da live, o vídeo montado diz que passagem está fora e leva ao ajuste.

const CORTE = { id: 'c1', projeto_id: 'v1', numero: 1, status: 'aprovado', inicio_seg: 0, fim_seg: 60 } as Corte;
const CAIXA = { x: 0, y: 0, w: 1, h: 1 };

function desenhar(corte: Partial<Corte> = {}) {
  const c = { ...CORTE, ...corte };
  const client = new QueryClient();
  client.setQueryData(['sincronia-por-parte', c.id, c.inicio_seg, c.fim_seg], {
    medida: 'sem_medida', caixas: { webcam: CAIXA, tela: CAIXA }, automaticas: [],
    webcam_atrasada: [{ inicio_seg: 10, fim_seg: 40, atraso_ms: 700, ja_corrige_ms: 0 }, { inicio_seg: 40, fim_seg: 60, atraso_ms: -400, ja_corrige_ms: 0 }],
  });
  return renderToStaticMarkup(
    <QueryClientProvider client={client}><MemoryRouter><AvisoDaWebcamNoVideo cortes={[c]} /></MemoryRouter></QueryClientProvider>,
  );
}

describe('o aviso da webcam no vídeo montado', () => {
  it('diz onde, quanto, e abre o corte no ajuste', () => {
    const html = desenhar();
    expect(html).toContain('00:00:10 → 00:00:40, cerca de 0,7 s atrasada; 00:00:40 → 00:01:00, cerca de 0,4 s adiantada.');
    expect(html).toContain('href="/projetos/v1/cortes/c1"');
  });

  it('fica só com o que falta responder, e some com tudo respondido', () => {
    const primeira = { inicio_seg: 10, fim_seg: 40, atraso_ms: 700, alvo: 'webcam' as const };
    expect(desenhar({ sincronia_por_parte: [primeira] })).not.toContain('0,7 s');
    expect(desenhar({ sincronia_por_parte: [{ ...primeira, fim_seg: 60, atraso_ms: 0 }] })).toBe('');
    expect(desenhar({ audio_offset_ms: 300 })).toBe('');
  });

  it('corte riscado não pede nada', () => {
    expect(desenhar({ status: 'rejeitado' })).toBe('');
  });
});
