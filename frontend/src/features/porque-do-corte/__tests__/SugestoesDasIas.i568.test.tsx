import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import type { Corte } from '@/types/models';
import { PorQueDoCorteModal } from '../PorQueDoCorteModal';
import { SugestoesDasIas, SugestoesNaLinha } from '../SugestoesDasIas';

// RN-53 (#568): o corte juntado mostra o intervalo que cada IA sugeriu.

vi.mock('react-dom', async (original) => ({
  ...(await original<typeof import('react-dom')>()),
  createPortal: (filho: unknown) => filho,
}));
vi.mock('../MudancasDoCorte', async (original) => ({
  ...(await original<typeof import('../MudancasDoCorte')>()),
  useDiffDoCorte: () => null,
}));

const SUGESTOES: Corte['sugestoes_ia'] = [
  { modelo: 'claude', inicio_seg: 600, fim_seg: 1200, titulo: 'A tese inteira' },
  { modelo: 'gemini', inicio_seg: 900, fim_seg: 1200, titulo: 'Só a conclusão' },
];

const texto = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();

describe('SugestoesNaLinha', () => {
  it('mostra o intervalo de cada IA, cada um com o seu nome', () => {
    expect(texto(renderToStaticMarkup(<SugestoesNaLinha sugestoes={SUGESTOES} />))).toBe(
      'Claude 00:10:00 → 00:20:00 Gemini 00:15:00 → 00:20:00',
    );
  });

  it.each([[[]], [undefined]])('corte de uma IA só não ganha linha (%s)', (vazio) => {
    expect(renderToStaticMarkup(<SugestoesNaLinha sugestoes={vazio} />)).toBe('');
    expect(renderToStaticMarkup(<SugestoesDasIas sugestoes={vazio} />)).toBe('');
  });
});

describe('o porquê do corte juntado', () => {
  const abrir = (extra: Partial<Corte>) => {
    vi.stubGlobal('document', { querySelector: () => null, body: {} });
    const corte = { id: 'c1', numero: 1, titulo_proposto: 'T', score: {}, ...extra } as unknown as Corte;
    const html = renderToStaticMarkup(<PorQueDoCorteModal corte={corte} aoFechar={() => {}} />);
    vi.unstubAllGlobals();
    return texto(html);
  };

  it('diz intervalo, duração e título de cada sugestão, mesmo sem nota nem justificativa', () => {
    const tela = abrir({ sugestoes_ia: SUGESTOES });
    expect(tela).toContain('O que cada IA sugeriu');
    expect(tela).toContain('Claude · 00:10:00 → 00:20:00 (10:00) A tese inteira');
    expect(tela).toContain('Gemini · 00:15:00 → 00:20:00 (5:00) Só a conclusão');
  });

  it('no corte de uma IA só, nada disso aparece', () => {
    expect(abrir({ sugestoes_ia: [] })).not.toContain('O que cada IA sugeriu');
  });
});
