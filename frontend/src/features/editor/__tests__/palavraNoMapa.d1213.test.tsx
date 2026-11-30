import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import type { Corte } from '@/types/models';

// D-1213: no mapa do cabeçalho do editor, o corte só aprovado (sem render) diz "Aprovado",
// como Cortes da live desde a D-1152. "Pronto" é do corte com render final. A LUZ não muda:
// aprovado continua aceso (D-1150).

vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({ useProjeto: () => ({ data: undefined }) }));
vi.mock('@/features/channels/useMotivosDeExclusao', () => ({ useMotivosDeExclusao: () => ({ data: undefined }) }));

const { CabecalhoDoCorte } = await import('../CabecalhoDoCorte');

const corteDe = (id: string, numero: number, status: Corte['status'], isPosProducao = 0) =>
  ({
    id,
    numero,
    titulo_proposto: `Corte ${id}`,
    status,
    is_pos_producao: isPosProducao,
    inicio_seg: numero * 600,
    fim_seg: numero * 600 + 420,
    motivo_riscado: [],
  }) as unknown as Corte;

// O export marca `processado` já ao gerar o bruto: "soBruto" não tem render.
const CORTES = [
  corteDe('semBruto', 1, 'aprovado'),
  corteDe('soBruto', 2, 'processado'),
  corteDe('renderizado', 3, 'processado', 1),
  corteDe('proposto', 4, 'proposto'),
  corteDe('riscado', 5, 'rejeitado', 1),
  corteDe('reaprovado', 6, 'aprovado', 1),
];

function desenhar(abertoId: string) {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <CabecalhoDoCorte
          projetoId="p1"
          tituloLive="Live"
          duracaoLiveSeg={5400}
          cortes={CORTES}
          corte={CORTES.find((c) => c.id === abertoId)!}
          caminhoDoCorte={(c) => `/projetos/p1/cortes/${c.id}`}
        />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const pilula = (html: string, id: string) => html.match(new RegExp(`<a data-corte="${id}"[^>]*>.*?</a>`))![0];
const rotulo = (html: string, id: string) => pilula(html, id).match(/aria-label="([^"]*)"/)![1];
const classes = (html: string, id: string) => pilula(html, id).match(/<a [^>]*class="([^"]*)"/)![1].split(' ');
const selo = (html: string) => html.match(/data-parte="aberto"[^>]*><span[^>]*data-tom="([^"]*)"[^>]*>(?:<[^>]*>)*([^<]+)/)!.slice(1);

describe('D-1213 · a palavra no mapa do editor', () => {
  const html = desenhar('proposto');

  it.each([
    ['semBruto', 'aprovado'],
    ['soBruto', 'aprovado'],
    ['renderizado', 'pronto'],
    ['reaprovado', 'pronto'],
    ['proposto', 'proposto, aberto'],
    ['riscado', 'riscado'],
  ])('o rótulo do corte %s termina em "%s"', (id, fim) => {
    expect(rotulo(html, id).endsWith(`, ${fim}`)).toBe(true);
  });

  it.each([
    ['semBruto', 'neutro', 'Aprovado'],
    ['soBruto', 'neutro', 'Aprovado'],
    ['renderizado', 'convite', 'Pronto'],
  ])('o Selo do corte aberto (%s) diz %s · %s', (id, tom, texto) => {
    expect(selo(desenhar(id))).toEqual([tom, texto]);
  });

  it.each(['semBruto', 'soBruto', 'renderizado', 'reaprovado'])('a luz não muda: %s segue aceso', (id) => {
    expect(classes(html, id)).toContain('bg-fg/[.88]');
    expect(classes(html, id)).not.toContain('bg-vidro-3');
    // O número da pílula acesa é escuro: sem isso ele some no claro da pílula.
    expect(pilula(html, id)).toMatch(/<span class="text-app [^"]*">/);
  });

  it('proposto segue de vidro e riscado, tracejado', () => {
    expect(classes(html, 'proposto')).toContain('bg-vidro-3');
    expect(classes(html, 'proposto')).not.toContain('bg-fg/[.88]');
    expect(classes(html, 'riscado')).toContain('border-dashed');
    expect(classes(html, 'riscado')).not.toContain('bg-fg/[.88]');
  });
});
